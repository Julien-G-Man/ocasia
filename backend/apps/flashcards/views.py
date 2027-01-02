"""Flashcard API views: HTTP handling only; business logic and database access live in ``services``."""

import asyncio
import logging

from django.core.exceptions import PermissionDenied
from django.http import Http404
from rest_framework.exceptions import APIException, ParseError, Throttled
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.ai_engine import APIIntegrationError
from apps.core.ai_limits import AIExplainThrottle, AIGenerateThrottle
from apps.core.extraction_views import ExtractTextView

from .serializers import (
    ExplainFlashcardRequestSerializer,
    GenerateFlashcardsRequestSerializer,
    ReviewFlashcardRequestSerializer,
    SaveDeckRequestSerializer,
    UpdateFlashcardRequestSerializer,
)
from .services import FlashcardError, FlashcardGenerationError, FlashcardService

logger = logging.getLogger(__name__)


class FlashcardAPIView(APIView):
    """Turns failures into the ``{"error": ...}`` bodies the frontend reads."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]
    failure_message = "Flashcard request failed"
    timeout_message = "Flashcard request timed out"
    unavailable_message = "Flashcard service is unavailable"

    def validated(self, serializer_class) -> dict:
        if not self.request.body:
            raise FlashcardError("Request body is required")
        serializer = serializer_class(data=self.request.data)
        if not serializer.is_valid():
            raise FlashcardError("Invalid request data", errors=serializer.errors)
        return serializer.validated_data

    def enforce_ai_limit(self, throttle_class) -> None:
        """Called after validation, so that a rejected request doesn't use up the limit."""
        throttle = throttle_class()
        if not throttle.allow_request(self.request, self):
            minutes = int((throttle.wait() or 0) // 60) + 1
            raise Throttled(detail=f"You've reached the hourly AI limit. Please try again in {minutes} minute(s).")

    def handle_exception(self, exc):
        if isinstance(exc, FlashcardError):
            body = {"error": exc.detail}
            if exc.errors is not None:
                body["details"] = exc.errors
            return Response(body, status=exc.status_code)
        if isinstance(exc, ParseError):
            return Response({"error": "Invalid JSON body"}, status=400)
        if isinstance(exc, Throttled):
            return Response({"error": exc.detail, "detail": exc.detail}, status=429)
        if isinstance(exc, (APIException, Http404, PermissionDenied)):
            return super().handle_exception(exc)
        if isinstance(exc, asyncio.TimeoutError):
            return Response({"error": self.timeout_message}, status=504)
        if isinstance(exc, FlashcardGenerationError):
            logger.warning("Flashcards provider returned invalid output: %s", exc)
            return Response({"error": str(exc)}, status=502)
        if isinstance(exc, APIIntegrationError):
            logger.warning("Flashcards provider unavailable: %s", exc)
            return Response({"error": self.unavailable_message}, status=503)
        logger.error("%s for user_id=%s %s", self.failure_message, self.request.user.id, self.kwargs, exc_info=exc)
        return Response({"error": self.failure_message}, status=500)


class FlashcardExtractTextView(ExtractTextView):
    service = "flashcards"
    max_chars = 30_000


class GenerateFlashcardsView(FlashcardAPIView):
    failure_message = "Failed to generate flashcards"
    timeout_message = "Flashcard generation timed out"
    unavailable_message = "Flashcard generation service is unavailable"

    def post(self, request):
        data = self.validated(GenerateFlashcardsRequestSerializer)
        self.enforce_ai_limit(AIGenerateThrottle)
        return Response(FlashcardService(request.user).generate(**data))


class ExplainFlashcardView(FlashcardAPIView):
    failure_message = "Failed to explain flashcard"
    timeout_message = "Flashcard explanation timed out"
    unavailable_message = "Flashcard explanation service is unavailable"

    def post(self, request):
        data = self.validated(ExplainFlashcardRequestSerializer)
        return Response(FlashcardService(request.user).explain(
            before_generating=lambda: self.enforce_ai_limit(AIExplainThrottle), **data,
        ))


class SaveDeckView(FlashcardAPIView):
    failure_message = "Failed to save flashcard deck"

    def post(self, request):
        data = self.validated(SaveDeckRequestSerializer)
        deck_id = FlashcardService(request.user).save_deck(data["subject"], data["cards"])
        return Response({"deck_id": deck_id}, status=201)


class DeckListView(FlashcardAPIView):
    failure_message = "Failed to fetch decks"

    def get(self, request):
        try:
            page = int(request.query_params.get("page", 1))
            page_size = min(int(request.query_params.get("page_size", 20)), 100)  # Max 100 per page
        except (ValueError, TypeError):
            raise FlashcardError("Invalid pagination parameters")
        return Response(FlashcardService(request.user).list_decks(page, page_size))


class HistoryView(FlashcardAPIView):
    failure_message = "Failed to fetch flashcards history"

    def get(self, request):
        return Response(FlashcardService(request.user).history())


class DeckCardsView(FlashcardAPIView):
    failure_message = "Failed to fetch deck cards"

    def get(self, request, deck_id):
        return Response(FlashcardService(request.user).deck_cards(deck_id))

    def delete(self, request, deck_id):
        self.failure_message = "Failed to delete deck"
        FlashcardService(request.user).delete_deck(deck_id)
        return Response({"status": "deleted"})


class ReviewFlashcardView(FlashcardAPIView):
    failure_message = "Failed to review flashcard"

    def post(self, request):
        data = self.validated(ReviewFlashcardRequestSerializer)
        FlashcardService(request.user).review_card(data["card_id"], data["quality"])
        return Response({"status": "updated"})


class UpdateFlashcardView(FlashcardAPIView):
    failure_message = "Failed to update flashcard"

    def post(self, request):
        data = self.validated(UpdateFlashcardRequestSerializer)
        card = FlashcardService(request.user).update_card(data["card_id"], data["question"], data["answer"])
        return Response({"status": "updated", "card": card})


class DeleteFlashcardView(FlashcardAPIView):
    failure_message = "Failed to delete flashcard"

    def delete(self, request, card_id):
        deck_id = FlashcardService(request.user).delete_card(card_id)
        return Response({"status": "deleted", "deck_id": deck_id})

    post = delete
