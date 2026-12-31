from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.clash.models import ClashParticipant, ClashRoom
from apps.flashcards.models import Deck, Flashcard
from apps.tutor.models import TutorSession

from .models import ContactMessage, DeletedUser

CONTACT_URL = "/api/dashboard/contact/"
INBOX_URL = "/api/dashboard/admin/contact-messages/"
MESSAGE = {
    "name": "Ama",
    "email": "ama@example.com",
    "title": "Question about clash",
    "message": "How do I invite my classmates?",
}


@override_settings(SECURE_SSL_REDIRECT=False)
@mock.patch("apps.dashboard.views.send_contact_emails")
class ContactInboxTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_a_message_is_stored_and_emailed(self, send):
        self.assertEqual(self.client.post(CONTACT_URL, MESSAGE, format="json").status_code, 200)

        self.assertEqual(ContactMessage.objects.get().title, MESSAGE["title"])
        send.assert_called_once_with(**MESSAGE)

    def test_a_message_already_emailed_is_only_stored(self, send):
        self.client.post(CONTACT_URL, {**MESSAGE, "already_emailed": True}, format="json")

        self.assertEqual(ContactMessage.objects.count(), 1)
        send.assert_not_called()

    def test_ordinary_words_and_symbols_are_accepted(self, send):
        message = {**MESSAGE, "title": "Subscription", "message": "Is x < y in the description?"}

        self.assertEqual(self.client.post(CONTACT_URL, message, format="json").status_code, 200)
        self.assertEqual(ContactMessage.objects.get().message, message["message"])

    def test_only_admins_can_read_messages(self, send):
        self.client.post(CONTACT_URL, MESSAGE, format="json")
        student = User.objects.create_user(email="s@example.com", username="student", password="Pass-word-123")
        admin = User.objects.create_user(
            email="a@example.com", username="boss", password="Pass-word-123", is_admin=True
        )

        self.client.force_authenticate(student)
        self.assertEqual(self.client.get(INBOX_URL).status_code, 403)

        self.client.force_authenticate(admin)
        response = self.client.get(INBOX_URL)
        self.assertEqual(response.data["total"], 1)
        self.assertEqual(response.data["messages"][0]["email"], MESSAGE["email"])


@override_settings(SECURE_SSL_REDIRECT=False)
class AdminDeleteUserTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user(
            email="a@example.com", username="boss", password="Pass-word-123", is_admin=True
        )
        self.student = User.objects.create_user(
            email="s@example.com", username="student", password="Pass-word-123"
        )
        self.student_token = Token.objects.create(user=self.student).key
        self.client.force_authenticate(self.admin)

    def total_users(self):
        return self.client.get("/api/dashboard/admin/stats/").data["total_users"]

    def test_a_deleted_user_leaves_the_counts_and_is_signed_out(self):
        self.assertEqual(self.total_users(), 2)

        response = self.client.delete(f"/api/dashboard/admin/users/{self.student.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(pk=self.student.pk).exists())
        self.assertEqual(self.total_users(), 1)

        self.client.force_authenticate(None)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token}")
        rejected = self.client.get("/api/auth/me/")
        self.assertEqual((rejected.status_code, rejected.data["detail"]), (401, "Invalid token."))

    def test_deleting_a_missing_user_is_a_404(self):
        self.assertEqual(self.client.delete("/api/dashboard/admin/users/999999/").status_code, 404)


@override_settings(SECURE_SSL_REDIRECT=False)
class RestoreDeletedUserTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user(
            email="a@example.com", username="boss", password="Pass-word-123", is_admin=True
        )
        self.student = User.objects.create_user(
            email="s@example.com", username="student", password="Pass-word-123"
        )
        deck = Deck.objects.create(user=self.student, title="Cells", subject="Biology")
        Flashcard.objects.create(deck=deck, question="Q", answer="A")
        room = ClashRoom.objects.create(host=self.student, subject="Biology", num_questions=1)
        for user in (self.student, self.admin):
            ClashParticipant.objects.create(room=room, user=user, display_name=user.username, score=7)
        self.chat = TutorSession.objects.create(user=self.student, session_id="chat-1")
        self.joined = User.objects.get(pk=self.student.pk).date_joined
        self.client.force_authenticate(self.admin)

    def remove(self):
        self.client.delete(f"/api/dashboard/admin/users/{self.student.id}/")
        return DeletedUser.objects.get()

    def restore(self, entry):
        return self.client.post(f"/api/dashboard/admin/deleted-users/{entry.id}/restore/")

    def test_restore_brings_back_the_account_and_everything_removed_with_it(self):
        entry = self.remove()
        self.assertFalse(Deck.objects.exists() or ClashRoom.objects.exists())
        listed = self.client.get("/api/dashboard/admin/deleted-users/").data["users"]
        self.assertEqual(listed[0]["email"], "s@example.com")
        self.assertNotIn("data", listed[0])

        response = self.restore(entry)
        self.assertEqual(response.status_code, 200, response.data)

        student = User.objects.get(pk=self.student.pk)
        self.assertTrue(student.check_password("Pass-word-123"))
        self.assertEqual(student.date_joined.replace(microsecond=0), self.joined.replace(microsecond=0))
        self.assertEqual(Flashcard.objects.get().deck.user, student)
        self.assertEqual(ClashParticipant.objects.filter(score=7).count(), 2)
        self.chat.refresh_from_db()
        self.assertEqual(self.chat.user, student)
        self.assertFalse(DeletedUser.objects.exists())

    def test_restore_refuses_when_the_email_is_taken_again(self):
        entry = self.remove()
        User.objects.create_user(email="s@example.com", username="newcomer", password="Pass-word-123")

        self.assertEqual(self.restore(entry).status_code, 409)
        self.assertTrue(DeletedUser.objects.exists())

    def test_permanent_delete_erases_the_archive(self):
        entry = self.remove()

        response = self.client.delete(f"/api/dashboard/admin/deleted-users/{entry.id}/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(DeletedUser.objects.exists())

