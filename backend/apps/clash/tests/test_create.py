"""Creating a Clash room generates its questions in-process."""

from unittest.mock import AsyncMock, patch

from django.core.cache import cache
from django.test import TestCase, override_settings

from apps.clash.models import ClashRoom
from apps.clash.tests.test_views import client_for, make_user
from apps.core.ai_engine import APIIntegrationError
from apps.quiz.services import QuizGenerationError

QUESTION = {"question": "Q", "type": "mcq", "options": ["a", "b", "c", "d"], "answer": "A"}


@override_settings(SECURE_SSL_REDIRECT=False)
@patch("apps.clash.services.generate_quiz", new_callable=AsyncMock)
class CreateClashTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client_ = client_for(make_user("ama"))

    def _create(self, **payload):
        return self.client_.post("/api/clash/create/", {"subject": "Biology", **payload}, format="json")

    def test_stores_generated_questions(self, generate):
        generate.return_value = {"mcq_questions": [QUESTION] * 5}

        response = self._create(num_questions=5)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["num_questions"], 5)
        room = ClashRoom.objects.get(room_code=response.json()["room_code"])
        self.assertEqual(room.questions, [QUESTION] * 5)
        self.assertTrue(room.participants.get().is_host)

    def test_caps_the_question_count(self, generate):
        generate.return_value = {"mcq_questions": [QUESTION] * 30}

        self._create(num_questions=50)

        self.assertEqual(generate.await_args.kwargs["num_mcq"], 30)

    def test_rejects_bad_input_with_a_message(self, generate):
        for payload in ({"subject": "  "}, {"subject": "x" * 201}, {"num_questions": "lots"}):
            with self.subTest(payload=list(payload)):
                response = self._create(**payload)
                self.assertEqual(response.status_code, 400)
                self.assertIsInstance(response.json()["detail"], str)
        generate.assert_not_called()

    def test_creates_no_room_when_generation_fails(self, generate):
        for error, status in ((APIIntegrationError("down"), 503), (QuizGenerationError("bad"), 502)):
            with self.subTest(status=status):
                generate.side_effect = error
                self.assertEqual(self._create().status_code, status)
        self.assertFalse(ClashRoom.objects.exists())

    @patch("rest_framework.throttling.UserRateThrottle.get_rate", return_value="1/hour")
    def test_limits_how_often_a_user_can_generate(self, _rate, generate):
        generate.return_value = {"mcq_questions": [QUESTION] * 5}

        self._create()
        response = self._create()

        self.assertEqual(response.status_code, 429)
        self.assertIn("hourly AI limit", response.json()["detail"])
