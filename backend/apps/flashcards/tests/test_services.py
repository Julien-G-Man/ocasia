"""Flashcard service behaviour that must match the retired FastAPI endpoints."""

from unittest.mock import AsyncMock, patch

from django.test import SimpleTestCase

from apps.flashcards.services import (
    FlashcardGenerationError,
    explain_flashcard,
    generate_flashcards,
)

GENERATE_TEXT = "apps.flashcards.services.ai_client.generate_text"


class FlashcardServiceTests(SimpleTestCase):
    @patch(GENERATE_TEXT, new_callable=AsyncMock)
    async def test_reads_study_text_up_to_the_request_limit(self, generate_text):
        generate_text.return_value = '[{"question": "Q", "answer": "A"}]'
        text = "a" * 40_000 + "END-OF-NOTES"

        await generate_flashcards(text=text, subject="Biology")

        self.assertIn("END-OF-NOTES", generate_text.await_args.args[0])

    @patch(GENERATE_TEXT, new_callable=AsyncMock)
    async def test_explains_a_card(self, generate_text):
        generate_text.return_value = "  Chlorophyll absorbs light.  "

        explanation = await explain_flashcard(question="What absorbs light?", answer="Chlorophyll")

        self.assertEqual(explanation, "Chlorophyll absorbs light.")
        self.assertIn("What absorbs light?", generate_text.await_args.args[0])

    @patch(GENERATE_TEXT, new_callable=AsyncMock)
    async def test_rejects_an_empty_explanation(self, generate_text):
        generate_text.return_value = "   "

        with self.assertRaises(FlashcardGenerationError):
            await explain_flashcard(question="Q", answer="A")
