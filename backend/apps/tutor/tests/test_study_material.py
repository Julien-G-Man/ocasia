from unittest.mock import AsyncMock, patch

from django.test import SimpleTestCase, TestCase

from apps.quiz.prompts import build_quiz_prompt
from apps.tutor.agent.tools.content import _retrieved_study_text, generate_flashcards, generate_quiz
from apps.tutor.agent.tools.document import search_document
from apps.tutor.models import TutorDocument, TutorDocumentChunk
from apps.tutor.retrieval import RAGEngine

SEARCH = "apps.tutor.retrieval.rag_engine.search"


class SearchScopeTests(TestCase):
    def setUp(self):
        for name, metadata in (
            ("platform help", {"source_type": "platform_kb"}),
            ("my upload", {"source_type": "session_upload", "session_id": "mine"}),
            ("their upload", {"source_type": "session_upload", "session_id": "theirs"}),
        ):
            document = TutorDocument.objects.create(source_key=name, source_name=name)
            TutorDocumentChunk.objects.create(
                document=document, chunk_index=0, content=name,
                embedding=[0.1] * 1536, metadata=metadata,
            )

    def _visible(self, **scope):
        chunks = RAGEngine._visible_chunks(TutorDocumentChunk.objects.all(), **scope)
        return set(chunks.values_list("content", flat=True))

    def test_study_content_never_draws_on_the_platform_help_files(self):
        self.assertEqual(
            self._visible(source_type=None, session_id="mine", include_platform_kb=False),
            {"my upload"},
        )
        self.assertEqual(
            self._visible(source_type=None, session_id=None, include_platform_kb=False), set()
        )

    def test_chat_questions_can_still_use_the_platform_help_files(self):
        self.assertEqual(
            self._visible(source_type=None, session_id="mine", include_platform_kb=True),
            {"platform help", "my upload"},
        )


class StudyMaterialTests(SimpleTestCase):
    @patch(SEARCH, new_callable=AsyncMock, return_value=[])
    async def test_document_search_leaves_out_the_platform_help(self, search):
        await search_document("Binary search", session_id="mine")

        search.assert_awaited_once_with(
            "Binary search", top_k=5, session_id="mine", include_platform_kb=False
        )

    @patch(SEARCH, new_callable=AsyncMock, return_value=[])
    async def test_only_this_chats_uploads_are_searched(self, search):
        await _retrieved_study_text("Binary search", "mine")

        search.assert_awaited_once_with(
            "Binary search", top_k=8, session_id="mine", include_platform_kb=False
        )

    @patch(SEARCH, new_callable=AsyncMock)
    async def test_nothing_is_searched_without_a_chat(self, search):
        self.assertEqual(await _retrieved_study_text("Binary search", None), "")
        search.assert_not_awaited()

    @patch("apps.quiz.services.generate_quiz", new_callable=AsyncMock, return_value={})
    async def test_a_quiz_without_uploads_is_about_the_topic(self, service):
        await generate_quiz(subject="Binary search")

        self.assertIn("Topic: Binary search", service.await_args.kwargs["study_text"])

    @patch("apps.flashcards.services.FlashcardService.generate_flashcards", new_callable=AsyncMock, return_value={})
    async def test_flashcards_without_uploads_are_about_the_topic(self, service):
        await generate_flashcards(subject="Binary search")

        self.assertIn("Topic: Binary search", service.await_args.kwargs["text"])

    def test_uploads_that_miss_the_topic_do_not_change_the_subject(self):
        prompt = build_quiz_prompt(
            subject="Binary search", study_text="Notes on cells.", difficulty="medium",
            num_mcq=3, num_short=0, source_type="retrieval",
        )

        self.assertIn("about the Subject", prompt)
        self.assertNotIn("must be supported by the study material", prompt)
