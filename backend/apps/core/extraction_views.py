"""The upload-and-read endpoint. Each service subclasses it, so its logs carry its own name."""

import logging

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.shared.extraction import extract_file_text

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


class ExtractTextView(APIView):
    permission_classes = [IsAuthenticated]
    service: str          # app name, used as the logger name
    max_chars = 50_000

    def post(self, request):
        logger = logging.getLogger(f"apps.{self.service}.extraction")
        file = request.FILES.get("slide_file")
        if not file:
            return _refused("No file uploaded")
        if file.size > MAX_UPLOAD_BYTES:
            logger.info("File too large: file=%r size=%d bytes user=%s", file.name, file.size, request.user.email)
            return _refused("File too large (max 10MB)")

        logger.info("Extracting text: file=%r size=%d bytes user=%s", file.name, file.size, request.user.email)
        try:
            text = extract_file_text(file)
        except ValueError as exc:
            logger.info("Extraction refused: file=%r reason=%s", file.name, exc)
            return _refused(str(exc))
        except Exception:
            logger.exception("Text extraction failed: file=%r user=%s", file.name, request.user.email)
            return _refused("Failed to extract text from file. Please try a different file.",
                            status.HTTP_500_INTERNAL_SERVER_ERROR)

        if not text:
            logger.warning("No text found: file=%r user=%s", file.name, request.user.email)
            return _refused(
                "No text could be extracted from this file. "
                "If this is a scanned/image-based PDF (common with matrix-heavy slides), "
                "please export to DOCX/TXT or upload a text-based PDF."
            )

        logger.info("Extracted %d characters: file=%r user=%s", len(text), file.name, request.user.email)
        if len(text) > self.max_chars:
            text = text[: self.max_chars - 100] + "... [truncated]"
        return Response({"text": text})


def _refused(message, code=status.HTTP_400_BAD_REQUEST):
    return Response({"error": message}, status=code)
