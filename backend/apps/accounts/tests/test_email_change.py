from datetime import datetime, timedelta
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.accounts.services import email_change_tokens
from apps.accounts.tests.helpers import _InlineThread


CHANGE_URL = "/api/profile/email/"
CONFIRM_CHANGE_URL = "/api/auth/confirm-email-change/"


@override_settings(FRONTEND_URL="https://app.example", SECURE_SSL_REDIRECT=False)
@mock.patch("apps.accounts.views.threading.Thread", _InlineThread)
@mock.patch("apps.accounts.services._send_email")
class EmailChangeTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="ama@example.com", username="ama", password="Old-password-123",
            is_email_verified=True, google_sub="google-1",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def ask(self, email="new@example.com", password="Old-password-123"):
        return self.client.post(CHANGE_URL, {"email": email, "password": password})

    def mailed(self, send):
        return [call.kwargs["to_email"] for call in send.call_args_list]

    def link(self, send):
        body = next(c.kwargs["text_body"] for c in send.call_args_list if "confirm-email-change" in c.kwargs["text_body"])
        url = next(word for word in body.split() if "confirm-email-change" in word)
        return {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}

    def confirm(self, params):
        self.client.credentials()
        return self.client.post(CONFIRM_CHANGE_URL, params)

    def test_confirming_moves_the_account_and_signs_everyone_out(self, send):
        response = self.ask()

        self.assertEqual(response.data["user"]["email"], "ama@example.com")
        self.assertEqual(response.data["user"]["pending_email"], "new@example.com")
        self.assertEqual(sorted(self.mailed(send)), ["ama@example.com", "new@example.com"])
        link = self.link(send)
        self.assertEqual(self.confirm(link).status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual((self.user.email, self.user.pending_email, self.user.google_sub), ("new@example.com", "", None))
        self.assertTrue(self.user.is_email_verified)
        self.assertFalse(Token.objects.filter(user=self.user).exists())
        self.assertEqual(self.confirm(link).status_code, 400)

    def test_needs_the_password(self, send):
        response = self.ask(password="wrong-password")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.mailed(send), [])

    def test_a_taken_address_looks_the_same_but_gets_no_link(self, send):
        User.objects.create_user(email="new@example.com", username="other")

        response = self.ask()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.mailed(send), ["ama@example.com"])

    def test_address_taken_while_waiting(self, send):
        self.ask()
        link = self.link(send)
        User.objects.create_user(email="new@example.com", username="other")

        response = self.confirm(link)

        self.assertEqual(response.data["detail"], "That address is no longer available.")

    def test_unverified_old_address_gets_no_warning(self, send):
        User.objects.filter(pk=self.user.pk).update(is_email_verified=False)
        self.user.refresh_from_db()
        self.client.force_authenticate(self.user)

        self.ask()

        self.assertEqual(self.mailed(send), ["new@example.com"])

    def test_link_dies_on_cancel_newer_request_password_change_and_after_an_hour(self, send):
        def fresh_link():
            send.reset_mock()
            self.ask()
            return self.link(send)

        cancelled = fresh_link()
        self.client.delete(CHANGE_URL)
        self.assertEqual(self.client.post(CONFIRM_CHANGE_URL, cancelled).status_code, 400)

        older = fresh_link()
        send.reset_mock()
        self.ask("newer@example.com")
        self.assertEqual(self.client.post(CONFIRM_CHANGE_URL, older).status_code, 400)

        late = fresh_link()
        later = datetime.now() + timedelta(hours=1, minutes=1)
        with mock.patch.object(email_change_tokens, "_now", return_value=later):
            self.assertEqual(self.client.post(CONFIRM_CHANGE_URL, late).status_code, 400)

        cache.clear()
        before_password = fresh_link()
        changed = self.client.post("/api/auth/change-password/", {
            "old_password": "Old-password-123", "new_password": "N3w-password-456",
            "confirm_password": "N3w-password-456",
        })
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.confirm(before_password).status_code, 400)
