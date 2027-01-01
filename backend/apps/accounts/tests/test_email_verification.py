from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.accounts.tests.helpers import _InlineThread


@override_settings(FRONTEND_URL="https://app.example", SECURE_SSL_REDIRECT=False)
@mock.patch("apps.accounts.views.threading.Thread", _InlineThread)
@mock.patch("apps.accounts.services._send_email")
class EmailVerificationTests(APITestCase):
    def setUp(self):
        cache.clear()

    def signup(self):
        return self.client.post(
            "/api/auth/signup/",
            {"email": "kofi@example.com", "username": "kofi", "password": "Str0ng-password-1"},
        )

    def emailed_params(self, send):
        link = next(
            line for line in send.call_args.kwargs["text_body"].splitlines()
            if line.startswith("https://app.example/auth/verify-email?")
        )
        return {k: v[0] for k, v in parse_qs(urlparse(link).query).items()}

    def test_signup_emails_the_token_and_does_not_return_it(self, send):
        response = self.signup()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(set(response.data), {"token", "user"})
        self.assertEqual(send.call_args.kwargs["to_email"], "kofi@example.com")

        params = self.emailed_params(send)
        self.client.post("/api/auth/login/", {"identifier": "kofi", "password": "Str0ng-password-1"})
        self.assertEqual(self.client.post("/api/auth/verify-email/", params).status_code, 200)
        self.assertTrue(User.objects.get(username="kofi").is_email_verified)

    def test_resend_does_not_return_the_token(self, send):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.signup().data['token']}")
        send.reset_mock()

        response = self.client.post("/api/auth/resend-verification/")

        self.assertEqual(set(response.data), {"detail"})
        send.assert_called_once()

    def test_profile_update_changes_the_username_but_never_the_email(self, send):
        token = self.signup().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.client.post("/api/auth/verify-email/", self.emailed_params(send))
        send.reset_mock()

        response = self.client.post(
            "/api/profile/update-profile/", {"username": "kofi2", "email": "new@example.com"})

        self.assertEqual(response.status_code, 200)
        user = User.objects.get(username="kofi2")
        self.assertNotEqual(user.email, "new@example.com")
        self.assertTrue(user.is_email_verified)
        send.assert_not_called()
