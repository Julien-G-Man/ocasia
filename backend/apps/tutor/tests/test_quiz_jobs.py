import asyncio
import json
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.accounts.models import User
from apps.core.ai_engine import APIIntegrationError
from apps.quiz.models import GeneratedQuiz
from apps.tutor.conversations import TutorConversationStore
from apps.tutor.models import TutorMessage, TutorSession
from apps.tutor.views import TutorQuizFromAgentView, TutorSessionDetailView

QUIZ = {
    "subject": "Thermodynamics",
    "difficulty": "medium",
    "mcq_questions": [{"question": "Q?", "options": ["A", "B", "C", "D"], "answer": "A"}],
    "short_questions": [],
}
GENERATE = "apps.tutor.agent.tools.content.generate_quiz"


# TransactionTestCase: the job saves from its own thread, which only sees committed rows.
@override_settings(FRONTEND_URL="https://app.example")
class TutorQuizFromAgentTests(TransactionTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user(email="quiz@example.com", username="quiz")
        self.session = TutorSession.objects.create(session_id="quiz-session", user=self.user)

    def _post(self):
        request = self.factory.post(
            "/api/tutor/quiz/from-agent/",
            {"topic": "Thermodynamics", "num_questions": 5, "time_limit": 10, "session_id": "quiz-session"},
            format="json",
        )
        force_authenticate(request, user=self.user)
        return TutorQuizFromAgentView.as_view()(request)

    def _events(self, response):
        async def collect():
            return [chunk async for chunk in response.streaming_content]

        lines = b"".join(async_to_sync(collect)()).decode().split("\n")
        return [json.loads(line[6:]) for line in lines if line.startswith("data: ")]

    @patch(GENERATE, new_callable=AsyncMock, return_value=QUIZ)
    def test_streams_progress_then_the_link_to_the_new_quiz(self, generate):
        response = self._post()

        self.assertEqual(response["Content-Type"], "text/event-stream")
        events = self._events(response)
        quiz = GeneratedQuiz.objects.get()
        link = f"https://app.example/quiz/play/{quiz.id}"
        self.assertEqual(events[0], {"type": "quiz", "quiz_id": str(quiz.id)})
        self.assertEqual(events[-1]["type"], "done")
        self.assertEqual(events[-1]["status"], "ready")
        self.assertIn(link, events[-1]["message"])
        self.assertEqual(quiz.quiz_data["id"], str(quiz.id))
        self.assertEqual(quiz.quiz_data["time_limit"], 10)
        message = TutorMessage.objects.get(session=self.session)
        self.assertEqual(message.quiz, quiz)
        self.assertIn(link, message.content)
        self.assertEqual(generate.await_args.kwargs["session_id"], "quiz-session")

    @patch(GENERATE, new_callable=AsyncMock, side_effect=APIIntegrationError("key sk-secret rejected"))
    def test_a_failure_is_reported_to_the_student_and_the_agent(self, generate):
        events = self._events(self._post())

        quiz = GeneratedQuiz.objects.get()
        self.assertEqual(quiz.status, GeneratedQuiz.FAILED)
        self.assertEqual(events[-1]["status"], "failed")
        self.assertIn("unavailable", events[-1]["message"])
        self.assertNotIn("sk-secret", events[-1]["message"])
        history = TutorConversationStore.history_for_session(self.session, [])
        self.assertIn("couldn't generate", history[-1]["content"])

    def test_the_progress_steps_are_streamed(self):
        async def generate(**kwargs):
            kwargs["on_step"]("Writing the questions")
            await asyncio.sleep(0)
            return QUIZ

        with patch(GENERATE, side_effect=generate):
            events = self._events(self._post())

        self.assertIn({"type": "step", "label": "Writing the questions"}, events)

    def test_requires_authentication(self):
        request = self.factory.post("/api/tutor/quiz/from-agent/", {"topic": "Heat"}, format="json")

        self.assertEqual(TutorQuizFromAgentView.as_view()(request).status_code, 401)

    def test_reloading_the_session_shows_the_current_quiz_status(self):
        quiz = GeneratedQuiz.objects.create(user=self.user, subject="Heat")
        TutorMessage.objects.create(session=self.session, sender="ai", content="old text", quiz=quiz)
        TutorMessage.objects.create(session=self.session, sender="ai", content='__QUIZ__:{"subject": "Old"}')
        request = self.factory.get("/api/tutor/sessions/quiz-session/")
        force_authenticate(request, user=self.user)

        messages = TutorSessionDetailView.as_view()(request, session_id="quiz-session").data["messages"]
        history = TutorConversationStore.history_for_session(self.session, [])

        self.assertEqual((messages[0]["quiz_id"], messages[0]["quiz_status"]), (str(quiz.id), "generating"))
        self.assertIn("I'm generating your quiz", messages[0]["content"])
        # The browser still gets the old quiz card; the model only needs its title.
        self.assertTrue(messages[1]["content"].startswith("__QUIZ__:"))
        self.assertEqual(history[1]["content"], "Quiz generated: Old")
