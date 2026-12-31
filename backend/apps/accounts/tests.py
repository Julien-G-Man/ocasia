from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import User
from .services import email_verification_tokens, get_uid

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
        response = self.confirm(get_uid(self.user), email_verification_tokens.make_token(self.user))

        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-password-123"))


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

    def test_changing_email_needs_the_new_address_verified(self, send):
        token = self.signup().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        old_link = self.emailed_params(send)
        self.client.post("/api/auth/verify-email/", old_link)

        send.reset_mock()
        self.client.post("/api/profile/update-profile/", {"username": "kofi2"})
        send.assert_not_called()
        self.assertTrue(User.objects.get(username="kofi2").is_email_verified)

        response = self.client.post("/api/profile/update-profile/", {"email": "new@example.com"})
        self.assertFalse(response.data["user"]["is_email_verified"])
        self.assertEqual(send.call_args.kwargs["to_email"], "new@example.com")
        self.assertEqual(self.client.post("/api/auth/verify-email/", old_link).status_code, 400)


@override_settings(SECURE_SSL_REDIRECT=False)
@mock.patch.dict("os.environ", {"GOOGLE_OAUTH_CLIENT_ID": "client-id"})
class GoogleAuthTests(APITestCase):
    def setUp(self):
        cache.clear()

    def google(self, email, sub="google-1", email_verified=True):
        claims = {"email": email, "sub": sub, "email_verified": email_verified}
        with mock.patch("apps.accounts.google_auth.id_token.verify_oauth2_token", return_value=claims):
            return self.client.post("/api/auth/google/", {"token": "id-token"})

    def test_taken_username_gets_a_number(self):
        User.objects.create_user(email="ama@example.com", username="Ama", password="Old-password-123")

        response = self.google("ama@gmail.example")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["username"], "ama2")

    def password_login(self, identifier, password):
        return self.client.post("/api/auth/login/", {"identifier": identifier, "password": password})

    def test_first_google_sign_in_locks_out_whoever_registered_the_address(self):
        squatter = self.client.post(
            "/api/auth/signup/",
            {"email": "ama@gmail.example", "username": "squatter", "password": "Str0ng-password-1"},
        ).data["token"]

        self.assertEqual(self.google("ama@gmail.example").status_code, 200)

        self.assertEqual(self.password_login("squatter", "Str0ng-password-1").status_code, 401)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {squatter}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_password_set_after_linking_survives_the_next_google_sign_in(self):
        self.google("ama@gmail.example")
        user = User.objects.get(email="ama@gmail.example")
        self.assertFalse(user.has_usable_password())
        user.set_password("Chosen-password-7")
        user.save()

        self.assertEqual(self.google("ama@gmail.example").status_code, 200)

        self.assertEqual(self.password_login("ama", "Chosen-password-7").status_code, 200)

    def test_another_google_account_or_unverified_email_is_refused(self):
        self.google("ama@gmail.example")

        self.assertEqual(self.google("ama@gmail.example", sub="google-2").status_code, 401)
        self.assertEqual(self.google("kofi@gmail.example", sub="google-3", email_verified=False).status_code, 401)

    def test_changing_email_drops_the_google_link(self):
        token = self.google("ama@gmail.example").data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

        with mock.patch("apps.accounts.views._send_in_background"):
            self.client.post("/api/profile/update-profile/", {"email": "new@example.com"})

        self.assertIsNone(User.objects.get(email="new@example.com").google_sub)

