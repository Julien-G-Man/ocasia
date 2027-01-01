from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from apps.accounts.models import User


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
