from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User

LOGIN_URL = "/api/auth/login/"


@override_settings(SECURE_SSL_REDIRECT=False)
@mock.patch("apps.accounts.services._send_email", new=mock.Mock())  # never send real mail
class AuthThrottleTests(APITestCase):
    def setUp(self):
        cache.clear()
        for name in ("ama", "kofi"):
            User.objects.create_user(email=f"{name}@example.com", username=name, password="Right-password-1")

    def login(self, identifier, password="wrong", **headers):
        return self.client.post(LOGIN_URL, {"identifier": identifier, "password": password}, **headers)

    def test_a_shared_network_can_sign_up_more_than_five_people(self):
        for n in range(8):
            response = self.client.post(
                "/api/auth/signup/",
                {"email": f"s{n}@example.com", "username": f"student{n}", "password": "Str0ng-password-1"},
            )
            self.assertEqual(response.status_code, 201)

    def test_guessing_is_limited_per_account_and_a_faked_header_does_not_help(self):
        for _ in range(10):
            self.assertEqual(self.login("ama").status_code, 401)

        blocked = self.login("ama", HTTP_X_FORWARDED_FOR="203.0.113.9")

        self.assertEqual(blocked.status_code, 429)
        self.assertIn("Too many attempts", blocked.data["detail"])
        self.assertEqual(self.login("kofi", "Right-password-1").status_code, 200)

    def test_one_blocked_address_does_not_lock_the_owner_out(self):
        for _ in range(60):
            self.login("ama", HTTP_CF_CONNECTING_IP="203.0.113.9")

        response = self.login("ama", "Right-password-1", HTTP_CF_CONNECTING_IP="198.51.100.4")

        self.assertEqual(response.status_code, 200)
