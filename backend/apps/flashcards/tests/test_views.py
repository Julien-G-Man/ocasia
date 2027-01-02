"""AI flashcard views run in-process and keep the response contract the app expects."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from django.core.cache import cache
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core.ai_engine import APIIntegrationError
from apps.flashcards import views
from apps.flashcards.services import FlashcardGenerationError

SERVICE = "apps.flashcards.services.FlashcardService"
GENERATE = f"{SERVICE}.generate_flashcards"
EXPLAIN = f"{SERVICE}.explain_flashcard"


@patch("apps.flashcards.services._record_latency", new=MagicMock())
class AiFlashcardViewTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def _post(self, view, payload):
        request = APIRequestFactory().post("/", payload, format="json")
        force_authenticate(request, SimpleNamespace(id=1, pk=1, is_authenticated=True))
        return view.as_view()(request)

    def _generate(self):
        return self._post(views.GenerateFlashcardsView, {"subject": "Biology", "text": "x" * 60})

    @patch(GENERATE, new_callable=AsyncMock)
    def test_returns_generated_cards(self, generate):
        generate.return_value = {"cards": [{"question": "Q", "answer": "A"}], "fallback_used": False}

        response = self._generate()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, generate.return_value)

    @patch(GENERATE, new_callable=AsyncMock)
    def test_maps_generation_failures_to_status_codes(self, generate):
        for error, status in (
            (APIIntegrationError("down"), 503),
            (FlashcardGenerationError("bad output"), 502),
            (asyncio.TimeoutError(), 504),
        ):
            with self.subTest(status=status):
                generate.side_effect = error
                self.assertEqual(self._generate().status_code, status)

    @patch(EXPLAIN, new_callable=AsyncMock)
    def test_explains_and_caches_on_the_card(self, explain):
        explain.return_value = "Because."
        card = MagicMock(explanation="", question="Q", answer="A")

        with patch(f"{SERVICE}._card", return_value=card):
            response = self._post(views.ExplainFlashcardView, {"card_id": 5})

        self.assertEqual(response.data["explanation"], "Because.")
        self.assertEqual(card.explanation, "Because.")
        card.save.assert_called_once_with(update_fields=["explanation"])

    @patch(EXPLAIN, new_callable=AsyncMock)
    def test_explain_reports_provider_outage(self, explain):
        explain.side_effect = APIIntegrationError("down")

        response = self._post(views.ExplainFlashcardView, {"question": "Q", "answer": "A"})

        self.assertEqual(response.status_code, 503)
