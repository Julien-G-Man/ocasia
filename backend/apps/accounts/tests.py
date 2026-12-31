from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import User
from .services import get_token, get_uid

REQUEST_URL = "/api/auth/request-password-reset/"
CONFIRM_URL = "/api/auth/confirm-password-reset/"


class _InlineThread:
    def __init__(self, target, args=(), daemon=None):
        self.run = lambda: target(*args)

    def start(self):
        self.run()


@override_settings(FRONTEND_URL="https://app.example", SECURE_SSL_REDIRECT=False)
@mock.patch("apps.accounts.views.threading.Thread", _InlineThread)
@mock.patch("apps.accounts.services._send_email")
class PasswordResetTests(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters
        self.user = User.objects.create_user(
            email="ama@example.com", username="ama", password="Old-password-123"
        )

    def confirm(self, uid, token):
        return self.client.post(
            CONFIRM_URL, {"uid": uid, "token": token, "new_password": "New-password-456"}
        )

    def test_link_goes_only_to_the_account_email(self, send):
        response = self.client.post(REQUEST_URL, {"email": self.user.email})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"detail"})
        self.assertEqual(send.call_args.kwargs["to_email"], self.user.email)

        link = next(
            line for line in send.call_args.kwargs["text_body"].splitlines()
            if line.startswith("https://app.example/auth/reset-password?")
        )
        params = {k: v[0] for k, v in parse_qs(urlparse(link).query).items()}
        self.assertEqual(self.confirm(**params).status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-password-456"))
        self.assertEqual(self.confirm(**params).status_code, 400)  # works once

    def test_unknown_email_gets_the_same_response(self, send):
        known = self.client.post(REQUEST_URL, {"email": self.user.email})
        send.reset_mock()
        unknown = self.client.post(REQUEST_URL, {"email": "nobody@example.com"})

        self.assertEqual((unknown.status_code, unknown.data), (known.status_code, known.data))
        send.assert_not_called()

    def test_verification_token_cannot_reset_a_password(self, send):
        response = self.confirm(get_uid(self.user), get_token(self.user))

        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-password-123"))
