"""Library business logic and database access; the views only deal with HTTP."""

import logging

import httpx
from django.core.cache import cache
from django.db.models import F, Q

from apps.core.shared.extraction import extract_pdf_text

from .helpers import SUBJECT_CHOICES, _cloudinary_candidate_urls, _upload_file
from .models import Material
from .serializers import MaterialSerializer

logger = logging.getLogger(__name__)

PAGE_SIZE = 12
MATERIALS_CACHE_TTL = 300  # 5 minutes

SUBJECT_LABEL_MAP = {s['value']: s['label'] for s in SUBJECT_CHOICES}


class MaterialError(Exception):
    """A request that cannot be met. The message is shown to the user."""

    def __init__(self, detail: str, status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


class MaterialService:
    """The shared library. ``user`` is needed only for a user's own uploads."""

    def __init__(self, user=None):
        self.user = user

    @staticmethod
    def browse(q: str, subject: str, page: int) -> dict:
        cache_key = f'mat:{_cache_version()}:{q}:{subject}:{page}'
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

        qs = Material.objects.filter(is_active=True).select_related('uploaded_by')
        if q:
            qs = qs.filter(
                Q(title__icontains=q) |
                Q(description__icontains=q) |
                Q(uploaded_by__username__icontains=q)
            )
        if subject:
            qs = qs.filter(subject__iexact=subject)

        total     = qs.count()
        materials = qs[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]

        used_subjects = (
            Material.objects
            .filter(is_active=True)
            .exclude(subject='')
            .values_list('subject', flat=True)
            .distinct()
        )
        subjects = [s for s in SUBJECT_CHOICES if s['value'] in used_subjects]

        result = {
            'materials':   MaterialSerializer(materials, many=True).data,
            'count':       total,
            'total_pages': max(1, -(-total // PAGE_SIZE)),
            'subjects':    subjects,
        }
        cache.set(cache_key, result, timeout=MATERIALS_CACHE_TTL)
        return result

    @staticmethod
    def detail(material_id: int) -> dict:
        return MaterialSerializer(_get_material(material_id)).data

    def own_uploads(self) -> list:
        materials = Material.objects.filter(uploaded_by=self.user).order_by('-created_at')
        return MaterialSerializer(materials, many=True).data

    def upload(self, *, file, title: str, description: str = '', subject: str = 'other') -> dict:
        try:
            file_url = _upload_file(file, self.user.id)
        except Exception:
            logger.exception('File upload failed for user %s', self.user.id)
            raise MaterialError('File upload failed. Please try again.', 500)

        material = Material.objects.create(
            uploaded_by=self.user,
            title=title,
            description=description,
            subject=subject,
            file_url=file_url,
            original_filename=file.name,
            file_size=file.size,
        )

        _bust_cache()
        logger.info('Material "%s" (file=%r) uploaded by %s', material.title, file.name, self.user.email)
        return MaterialSerializer(material).data

    def delete(self, material_id: int) -> None:
        """Only the uploader or an admin may delete."""
        material = _get_material(material_id, include_hidden=True)

        is_owner = material.uploaded_by_id == self.user.id
        is_admin = getattr(self.user, 'is_admin', False)
        if not (is_owner or is_admin):
            raise MaterialError('Permission denied.', 403)

        material.delete()
        _bust_cache()
        logger.info('Material %s deleted by %s', material_id, self.user.email)

    @staticmethod
    def download(material_id: int) -> str:
        """Count the download and return a link that works."""
        material = _get_material(material_id)
        # Counted in the database, so downloads made at the same moment all register.
        Material.objects.filter(id=material_id).update(download_count=F('download_count') + 1)
        return _working_url(material)

    @staticmethod
    def extract_text(material_id: int) -> dict:
        """The text of a PDF in the library, for making a quiz."""
        material = _get_material(material_id)

        if not material.original_filename.lower().endswith('.pdf'):
            raise MaterialError('Only PDF files can be extracted for quiz use.')

        logger.info('Extracting text from library material %s: file=%r', material_id, material.original_filename)
        file_bytes = _fetch_pdf(material)
        if not file_bytes:
            logger.error('Failed to fetch material %s for extraction from all candidate URLs', material_id)
            raise MaterialError('Could not retrieve the file. Please try again.', 502)

        text = extract_pdf_text(file_bytes, prefer_pdfplumber=True)
        if not text:
            logger.warning('No text found in material %s: file=%r', material_id, material.original_filename)
            raise MaterialError('Could not extract text. The PDF may be image-based or scanned.', 422)

        logger.info('Extracted %d characters from material %s', len(text), material_id)
        return {
            'text':    text[:50000],
            'subject': SUBJECT_LABEL_MAP.get(material.subject, material.subject),
            'title':   material.title,
        }


def _get_material(material_id: int, include_hidden: bool = False) -> Material:
    """A soft-deleted (inactive) material counts as missing unless asked for."""
    materials = Material.objects.all() if include_hidden else Material.objects.filter(is_active=True)
    try:
        return materials.get(id=material_id)
    except Material.DoesNotExist:
        raise MaterialError('No Material matches the given query.', 404)


def _cache_version():
    return cache.get('mat:v') or 0


def _bust_cache():
    cache.set('mat:v', _cache_version() + 1, timeout=None)


def _is_cloudinary_error(response) -> bool:
    """Cloudinary may return HTTP 200 with a JSON error payload for a missing resource."""
    content_type = (response.headers.get('content-type') or '').lower()
    body_preview = (response.text or '')[:200].lower()
    return ('application/json' in content_type) or ('"error"' in body_preview and 'resource not found' in body_preview)


def _working_url(material) -> str:
    """The first candidate link that serves the file, or the stored one if none does."""
    try:
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            for url in _cloudinary_candidate_urls(material.file_url, material.original_filename):
                try:
                    probe = client.get(url, headers={'Range': 'bytes=0-1023'})
                    if not _is_cloudinary_error(probe) and probe.status_code in (200, 206):
                        return url
                except Exception:
                    continue
    except Exception:
        logger.exception('Failed probing candidate download URLs for material %s', material.id)
    return material.file_url


def _fetch_pdf(material) -> bytes | None:
    try:
        with httpx.Client(timeout=30, follow_redirects=True) as client:
            for url in _cloudinary_candidate_urls(material.file_url, material.original_filename):
                try:
                    response = client.get(url)
                    if (response.status_code == 200 and response.content and not _is_cloudinary_error(response)
                            and response.content[:4] == b'%PDF'):
                        return response.content
                except Exception:
                    continue
    except Exception as e:
        logger.error('Failed to initialize HTTP client for material %s extraction: %s', material.id, e)
    return None
