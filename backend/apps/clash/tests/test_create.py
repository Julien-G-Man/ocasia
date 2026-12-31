"""Creating a Clash room generates its questions in-process."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from django.test import AsyncRequestFactory, SimpleTestCase

from apps.clash import views
from apps.core.ai_engine import APIIntegrationError
from apps.quiz.services import QuizGenerationError

VIEWS = "apps.clash.views"
QUESTION = {"question": "Q", "type": "mcq", "options": ["a", "b", "c", "d"], "answer": "A"}
USER = SimpleNamespace(id=1, pk=1, username="ama", is_authenticated=True)


@patch(f"{VIEWS}._authenticate", new=AsyncMock(return_value=(USER, None)))
@patch(f"{VIEWS}.ClashParticipant.objects.create")
@patch(f"{VIEWS}.ClashRoom.objects.create", side_effect=lambda **kw: SimpleNamespace(room_code="ABC123", **kw))
@patch(f"{VIEWS}.generate_quiz", new_callable=AsyncMock)
class CreateClashTests(SimpleTestCase):
    def _create(self, **payload):
        request = AsyncRequestFactory().post(
            "/", data=json.dumps({"subject": "Biology", **payload}), content_type="application/json"
        )
        return views.create_clash(request)

    async def test_stores_generated_questions(self, generate, create_room, add_host):
        generate.return_value = {"mcq_questions": [QUESTION] * 5}

        response = await self._create(num_questions=5)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(json.loads(response.content)["num_questions"], 5)
        self.assertEqual(create_room.call_args.kwargs["questions"], [QUESTION] * 5)
        add_host.assert_called_once()

    async def test_caps_the_question_count(self, generate, create_room, add_host):
        generate.return_value = {"mcq_questions": [QUESTION] * 30}

        await self._create(num_questions=50)

        self.assertEqual(generate.await_args.kwargs["num_mcq"], 30)

    async def test_creates_no_room_when_generation_fails(self, generate, create_room, add_host):
        for error, status in ((APIIntegrationError("down"), 503), (QuizGenerationError("bad"), 502)):
            with self.subTest(status=status):
                generate.side_effect = error
                self.assertEqual((await self._create()).status_code, status)
        create_room.assert_not_called()
