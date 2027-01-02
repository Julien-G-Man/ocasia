"""Flashcard service behaviour that must match the retired FastAPI endpoints."""

from unittest.mock import AsyncMock, patch

from django.test import SimpleTestCase

from apps.flashcards.services import (
    FlashcardGenerationError,
    FlashcardService,
)

GENERATE_TEXT = "apps.flashcards.services.ai_client.generate_text"


class FlashcardServiceTests(SimpleTestCase):
    @patch(GENERATE_TEXT, new_callable=AsyncMock)
    async def test_reads_study_text_up_to_the_request_limit(self, generate_text):
        generate_text.return_value = '[{"question": "Q", "answer": "A"}]'
        text = "a" * 40_000 + "END-OF-NOTES"

        await FlashcardService.generate_flashcards(text=text, subject="Biology")

        self.assertIn("END-OF-NOTES", generate_text.await_args.args[0])

    @patch(GENERATE_TEXT, new_callable=AsyncMock)
    async def test_a_large_deck_gets_more_room_for_the_reply(self, generate_text):
        generate_text.return_value = '[{"question": "Q", "answer": "A"}]'

        await FlashcardService.generate_flashcards(text="a" * 100, subject="Maths", num_cards=25)

        self.assertEqual(generate_text.await_args.kwargs["max_tokens"], 2000)

    @patch(GENERATE_TEXT, new_callable=AsyncMock)
    async def test_explains_a_card(self, generate_text):
        generate_text.return_value = "  Chlorophyll absorbs light.  "

        explanation = await FlashcardService.explain_flashcard(question="What absorbs light?", answer="Chlorophyll")

        self.assertEqual(explanation, "Chlorophyll absorbs light.")
        self.assertIn("What absorbs light?", generate_text.await_args.args[0])

    @patch(GENERATE_TEXT, new_callable=AsyncMock)
    async def test_rejects_an_empty_explanation(self, generate_text):
        generate_text.return_value = "   "

        with self.assertRaises(FlashcardGenerationError):
            await FlashcardService.explain_flashcard(question="Q", answer="A")
