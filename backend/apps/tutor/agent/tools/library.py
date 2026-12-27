"""Agent tool for browsing the community materials library."""

import logging

from asgiref.sync import sync_to_async

logger = logging.getLogger(__name__)

# The library is small, so the model reads the whole list and matches by meaning:
# it can offer "AI Engineering" for "agentic engineering", which a text search cannot.
MAX_MATERIALS = 200


def _query_materials():
    """Query active materials in a worker thread (sync ORM)."""
    from apps.materials.models import Material

    qs = Material.objects.filter(is_active=True).select_related("uploaded_by")
    return list(qs.order_by("-created_at")[:MAX_MATERIALS])


async def list_library_materials() -> dict:
    """List the community study materials with direct file links the student can open.

    Each material includes an absolute ``url`` (Cloudinary secure URL) so the
    tutor can present it as a markdown link that opens in a new tab.
    """
    from apps.materials.helpers import SUBJECT_CHOICES

    try:
        rows = await sync_to_async(_query_materials)()
    except Exception as exc:
        logger.exception("Tutor library listing failed")
        return {"materials": [], "error": str(exc)}

    labels = {item["value"]: item["label"] for item in SUBJECT_CHOICES}
    materials = [
        {
            "id": row.id,
            "title": row.title,
            "description": row.description[:150],
            "subject": labels.get(row.subject, row.subject),
            "filename": row.original_filename,
            "url": row.file_url,
            "size": row.file_size_display,
            "uploader": row.uploaded_by.username if row.uploaded_by else "Anonymous",
        }
        for row in rows
    ]
    return {
        "materials": materials,
        "count": len(materials),
        "message": "" if materials else "The library has no materials yet.",
    }
