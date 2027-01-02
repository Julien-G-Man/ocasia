"""Library API views: HTTP handling only; business logic and database access live in ``services``."""

from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import MaterialUploadSerializer
from .services import MaterialError, MaterialService


class MaterialAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def handle_exception(self, exc):
        if isinstance(exc, MaterialError):
            return Response({'detail': exc.detail}, status=exc.status_code)
        return super().handle_exception(exc)


class PublicMaterialAPIView(MaterialAPIView):
    """Open to everyone; a sent token is ignored."""
    permission_classes = [AllowAny]
    authentication_classes = []


class MaterialListView(PublicMaterialAPIView):
    """GET /api/materials/ — public browse with search, subject filter, pagination."""

    def get(self, request):
        try:
            page = max(1, int(request.query_params.get('page', 1)))
        except (TypeError, ValueError):
            page = 1

        return Response(MaterialService.browse(
            q=request.query_params.get('q', '').strip(),
            subject=request.query_params.get('subject', '').strip(),
            page=page,
        ))


class MaterialUploadView(MaterialAPIView):
    """POST /api/materials/upload/ — authenticated multipart upload."""
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        serializer = MaterialUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(MaterialService(request.user).upload(**serializer.validated_data), status=201)


class MaterialDeleteView(MaterialAPIView):
    """DELETE /api/materials/<id>/delete/ — owner or admin."""

    def delete(self, request, material_id):
        MaterialService(request.user).delete(material_id)
        return Response(status=204)


class MaterialDownloadView(PublicMaterialAPIView):
    """POST /api/materials/<id>/download/ — public, bumps counter, returns URL."""

    def post(self, request, material_id):
        return Response({'file_url': MaterialService.download(material_id)})


class MaterialExtractView(PublicMaterialAPIView):
    """POST /api/materials/<id>/extract/ — public, fetches PDF and returns text for quiz."""

    def post(self, request, material_id):
        return Response(MaterialService.extract_text(material_id))


class MaterialDetailView(PublicMaterialAPIView):
    """GET /api/materials/<id>/ — public"""

    def get(self, request, material_id):
        return Response(MaterialService.detail(material_id))


class MyMaterialsView(MaterialAPIView):
    """GET /api/materials/mine/ — authenticated user's own uploads."""

    def get(self, request):
        return Response({'results': MaterialService(request.user).own_uploads()})
