from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.dashboard.models import ContactMessage


CONTACT_URL = "/api/dashboard/contact/"
INBOX_URL = "/api/dashboard/admin/contact-messages/"
MESSAGE = {
    "name": "Ama",
    "email": "ama@example.com",
    "title": "Question about clash",
    "message": "How do I invite my classmates?",
}


@override_settings(SECURE_SSL_REDIRECT=False)
@mock.patch("apps.dashboard.services.EmailService.send_contact")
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
