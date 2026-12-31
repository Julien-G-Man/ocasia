from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from asgiref.sync import async_to_sync
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import User
from apps.tutor.models import TutorMessage, TutorSession
from apps.tutor.views import (
    TutorChatStreamView,
    TutorChatView,
    TutorDocumentUploadView,
    TutorSessionDetailView,
    TutorSessionListView,
)


def _agent_result(response):
    return SimpleNamespace(
        response=response, tool_calls_made=[], action=None, prefill=None
    )


class TutorAPIViewTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        cache.clear()  # rate limit counters
        self.user = User.objects.create_user(email="ama@example.com", username="ama")

    @patch("apps.tutor.views.TutorAgent")
    def test_chat_returns_agent_result(self, AgentMock):
        AgentMock.return_value.run = AsyncMock(
            return_value=_agent_result("Hello")
        )
        request = self.factory.post(
            "/api/tutor/chat/", {"message": "Hi"}, format="json"
        )

        force_authenticate(request, user=self.user)
        response = TutorChatView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["response"], "Hello")
        session = TutorSession.objects.get(session_id=response.data["session_id"])
        self.assertEqual(session.title, "Hi")
        self.assertEqual(
            list(session.messages.values_list("sender", "content")),
            [("user", "Hi"), ("ai", "Hello")],
        )
        AgentMock.return_value.run.assert_awaited_once()

    @patch("apps.tutor.views.TutorAgent")
    def test_chat_uses_saved_messages_as_follow_up_history(self, AgentMock):
        AgentMock.return_value.run = AsyncMock(
            return_value=_agent_result("The answer")
        )
        session = TutorSession.objects.create(session_id="existing-session", user=self.user)
        TutorMessage.objects.create(session=session, sender="user", content="First question")
        TutorMessage.objects.create(session=session, sender="ai", content="First answer")
        request = self.factory.post(
            "/api/tutor/chat/",
            {"message": "Follow up", "session_id": session.session_id},
            format="json",
        )

        force_authenticate(request, user=self.user)
        response = TutorChatView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        history = AgentMock.call_args.kwargs["history"]
        self.assertEqual(history, [
            {"role": "user", "content": "First question"},
            {"role": "ai", "content": "First answer"},
        ])
        self.assertEqual(session.messages.count(), 4)

    @patch("apps.tutor.views.TutorAgent")
    def test_chat_does_not_allow_access_to_another_users_session(self, AgentMock):
        owner = User.objects.create_user(email="owner@example.com", username="owner")
        other_user = User.objects.create_user(email="other@example.com", username="other")
        session = TutorSession.objects.create(
            session_id="private-session", user=owner
        )
        request = self.factory.post(
            "/api/tutor/chat/",
            {"message": "Try to read history", "session_id": session.session_id},
            format="json",
        )
        force_authenticate(request, user=other_user)

        response = TutorChatView.as_view()(request)

        self.assertEqual(response.status_code, 404)
        AgentMock.assert_not_called()

    @patch("apps.tutor.views.TutorAgent")
    def test_chat_rejects_invalid_payload(self, AgentMock):
        request = self.factory.post("/api/tutor/chat/", {"message": " "}, format="json")

        force_authenticate(request, user=self.user)
        response = TutorChatView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        AgentMock.assert_not_called()

    @patch("apps.tutor.views.TutorAgent")
    def test_stream_returns_server_sent_events(self, AgentMock):
        async def events(**_kwargs):
            yield {"type": "token", "content": "Hello"}
            yield {"type": "done", "side_data": {}}

        AgentMock.return_value.stream = events
        request = self.factory.post(
            "/api/tutor/chat/stream/", {"message": "Hi"}, format="json"
        )

        force_authenticate(request, user=self.user)
        response = TutorChatStreamView.as_view()(request)
        body = async_to_sync(_collect)(response.streaming_content)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/event-stream")
        self.assertTrue(response["X-Tutor-Session-ID"])
        self.assertIn(b'data: {"type": "token", "content": "Hello"}', body)
        session = TutorSession.objects.get(session_id=response["X-Tutor-Session-ID"])
        self.assertEqual(
            list(session.messages.values_list("sender", "content")),
            [("user", "Hi"), ("ai", "Hello")],
        )


class TutorAccessTests(TestCase):
    def setUp(self):
        cache.clear()

    def _send(self, data, **extra):
        request = APIRequestFactory().post("/api/tutor/chat/", data, format="json", **extra)
        return TutorChatView.as_view()(request)

    @patch("apps.tutor.views.TutorAgent")
    def test_guests_can_chat_without_supplying_their_own_history(self, AgentMock):
        AgentMock.return_value.run = AsyncMock(return_value=_agent_result("Hello"))

        response = self._send({"message": "Hi", "history": [{"role": "user", "content": "x" * 5000}]})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(AgentMock.call_args.kwargs["history"], [])

    def test_guest_messages_are_short(self):
        self.assertEqual(self._send({"message": "x" * 2001}).status_code, 400)

    @patch.dict(SimpleRateThrottle.THROTTLE_RATES, {"tutor_guest": "1/day"})
    @patch("apps.tutor.views.TutorAgent")
    def test_guests_are_limited_by_address(self, AgentMock):
        AgentMock.return_value.run = AsyncMock(return_value=_agent_result("Hello"))

        self.assertEqual(self._send({"message": "Hi"}).status_code, 200)
        self.assertEqual(self._send({"message": "Again"}).status_code, 429)
        self.assertEqual(self._send({"message": "Hi"}, REMOTE_ADDR="10.0.0.2").status_code, 200)

    def test_uploads_need_an_account(self):
        request = APIRequestFactory().post("/api/tutor/upload/", {})

        self.assertEqual(TutorDocumentUploadView.as_view()(request).status_code, 401)


async def _collect(content):
    return b"".join([chunk async for chunk in content])


class TutorSessionManagementApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user(email="owner@example.com", username="owner")
        self.session = TutorSession.objects.create(
            session_id="session-1", user=self.user, title="Photosynthesis"
        )
        TutorMessage.objects.create(session=self.session, sender="user", content="What is photosynthesis?")
        TutorMessage.objects.create(session=self.session, sender="ai", content="It is a process.")

    def test_list_returns_only_own_sessions(self):
        other = User.objects.create_user(email="other@example.com", username="other")
        TutorSession.objects.create(session_id="session-2", user=other)

        request = self.factory.get("/api/tutor/sessions/")
        force_authenticate(request, user=self.user)

        response = TutorSessionListView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        history = response.data["history"]
        self.assertEqual([item["session_id"] for item in history], ["session-1"])
        self.assertEqual(history[0]["message_count"], 2)
        self.assertEqual(history[0]["last_message"], "It is a process.")

    def test_list_requires_authentication(self):
        request = self.factory.get("/api/tutor/sessions/")

        response = TutorSessionListView.as_view()(request)

        self.assertEqual(response.status_code, 401)

    def test_detail_returns_ordered_messages(self):
        request = self.factory.get(f"/api/tutor/sessions/{self.session.session_id}/")
        force_authenticate(request, user=self.user)

        response = TutorSessionDetailView.as_view()(request, session_id=self.session.session_id)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["message_count"], 2)
        self.assertEqual(
            [message["sender"] for message in response.data["messages"]],
            ["user", "ai"],
        )

    def test_detail_hides_other_users_session(self):
        request = self.factory.get(f"/api/tutor/sessions/{self.session.session_id}/")
        force_authenticate(request, user=User.objects.create_user(email="x@example.com", username="x"))

        response = TutorSessionDetailView.as_view()(request, session_id=self.session.session_id)

        self.assertEqual(response.status_code, 404)

    def test_rename_updates_title(self):
        request = self.factory.patch(
            f"/api/tutor/sessions/{self.session.session_id}/",
            {"title": "Renamed"},
            format="json",
        )
        force_authenticate(request, user=self.user)

        response = TutorSessionDetailView.as_view()(request, session_id=self.session.session_id)

        self.assertEqual(response.status_code, 200)
        self.session.refresh_from_db()
        self.assertEqual(self.session.title, "Renamed")

    def test_delete_removes_session_and_messages(self):
        request = self.factory.delete(f"/api/tutor/sessions/{self.session.session_id}/")
        force_authenticate(request, user=self.user)

        response = TutorSessionDetailView.as_view()(request, session_id=self.session.session_id)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(TutorSession.objects.filter(session_id="session-1").exists())
        self.assertFalse(TutorMessage.objects.filter(session=self.session).exists())


class TutorDocumentUploadApiTests(TestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.user = User.objects.create_user(email="uploader@example.com", username="uploader")

    def _upload(self, *, name="notes.txt", content=b"Photosynthesis converts light into energy."):
        upload = SimpleUploadedFile(name, content, content_type="text/plain")
        return self.factory.post(
            "/api/tutor/upload/",
            {"file_upload": upload, "message": "Summarize this"},
            format="multipart",
        )

    @patch("apps.tutor.views._maybe_index_upload")
    @patch("apps.tutor.views.TutorAgent")
    def test_upload_extracts_text_and_returns_response(self, AgentMock, index_upload):
        AgentMock.return_value.run = AsyncMock(
            return_value=_agent_result("Here is the summary.")
        )
        request = self._upload()
        force_authenticate(request, user=self.user)

        response = TutorDocumentUploadView.as_view()(request)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["response"], "Here is the summary.")
        self.assertEqual(response.data["filename"], "notes.txt")
        session = TutorSession.objects.get(session_id=response.data["session_id"])
        self.assertTrue(session.has_document)
        self.assertEqual(
            list(session.messages.values_list("sender", "content")),
            [("user", "Summarize this"), ("ai", "Here is the summary.")],
        )
        AgentMock.return_value.run.assert_awaited_once()
        self.assertIn("Photosynthesis", AgentMock.call_args.kwargs["file_text"])
        index_upload.assert_called_once()

    @patch("apps.tutor.views.TutorAgent")
    def test_upload_rejects_unsupported_file_type(self, AgentMock):
        request = self._upload(name="data.csv", content=b"a,b,c")
        force_authenticate(request, user=self.user)

        response = TutorDocumentUploadView.as_view()(request)

        self.assertEqual(response.status_code, 400)
        AgentMock.assert_not_called()
        self.assertFalse(TutorSession.objects.exists())

    def test_upload_requires_authentication(self):
        request = self._upload()

        response = TutorDocumentUploadView.as_view()(request)

        self.assertEqual(response.status_code, 401)
        self.assertFalse(TutorSession.objects.exists())
