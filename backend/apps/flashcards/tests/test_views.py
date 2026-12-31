"""AI flashcard views run in-process and keep the response contract the app expects."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from django.test import AsyncRequestFactory, SimpleTestCase

from apps.core.ai_engine import APIIntegrationError
from apps.flashcards import views

VIEWS = "apps.flashcards.views"
GENERATE = "apps.flashcards.services.generate_flashcards"
EXPLAIN = "apps.flashcards.services.explain_flashcard"


@patch(f"{VIEWS}._record_ai_latency", new=AsyncMock())
@patch(f"{VIEWS}._get_authenticated_user_async", new=AsyncMock(return_value=(SimpleNamespace(id=1, pk=1, is_authenticated=True), None)))
class AiFlashcardViewTests(SimpleTestCase):
    def _post(self, view, payload):
        request = AsyncRequestFactory().post("/", data=json.dumps(payload), content_type="application/json")
        return view(request)

    def _generate(self):
        return self._post(views.generate_flashcards, {"subject": "Biology", "text": "x" * 60})

    @patch(GENERATE, new_callable=AsyncMock)
    async def test_returns_generated_cards(self, generate):
        generate.return_value = {"cards": [{"question": "Q", "answer": "A"}], "fallback_used": False}

        response = await self._generate()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), generate.return_value)

    @patch(GENERATE, new_callable=AsyncMock)
    async def test_maps_generation_failures_to_status_codes(self, generate):
        for error, status in (
            (APIIntegrationError("down"), 503),
            (views.services.FlashcardGenerationError("bad output"), 502),
            (asyncio.TimeoutError(), 504),
        ):
            with self.subTest(status=status):
                generate.side_effect = error
                self.assertEqual((await self._generate()).status_code, status)

    @patch(EXPLAIN, new_callable=AsyncMock)
    async def test_explains_and_caches_on_the_card(self, explain):
        explain.return_value = "Because."
        card = MagicMock(explanation="", question="Q", answer="A")

        with patch(f"{VIEWS}.Flashcard.objects.get", return_value=card):
            response = await self._post(views.explain_flashcard, {"card_id": 5})

        self.assertEqual(json.loads(response.content)["explanation"], "Because.")
        self.assertEqual(card.explanation, "Because.")
        card.save.assert_called_once_with(update_fields=["explanation"])

    @patch(EXPLAIN, new_callable=AsyncMock)
    async def test_explain_reports_provider_outage(self, explain):
        explain.side_effect = APIIntegrationError("down")

        response = await self._post(views.explain_flashcard, {"question": "Q", "answer": "A"})

        self.assertEqual(response.status_code, 503)
