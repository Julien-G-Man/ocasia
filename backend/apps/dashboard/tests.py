from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from apps.accounts.models import User

from .models import ContactMessage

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
