"""The admin's settings are enforced: maintenance mode, feature switches and daily limits."""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from apps.dashboard.models import DailyUsage, SystemSettings
from apps.dashboard.services.platform import PlatformGate, Refused

QUIZ = "/api/quiz/generate/"
CHAT = "/api/tutor/chat/"


@override_settings(SECURE_SSL_REDIRECT=False)
class PlatformSettingsTests(APITestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.student = User.objects.create_user(email="s@example.com", username="student", password="pass-1234!")
        self.admin = User.objects.create_user(email="a@example.com", username="boss", password="pass-1234!")
        self.admin.is_admin = True
        self.admin.save()

    def sign_in(self, user):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.get_or_create(user=user)[0].key}")

    def configure(self, **values):
        SystemSettings.get_instance()
        SystemSettings.objects.filter(pk=1).update(**values)

    def gate(self, path):
        request = self.client.post(path).wsgi_request
        request.META["HTTP_AUTHORIZATION"] = f"Token {Token.objects.get_or_create(user=self.student)[0].key}"
        return PlatformGate(request)

    def test_maintenance_refuses_everyone_but_admins(self):
        self.configure(maintenance_mode=True, maintenance_message="Back at noon")

        guest = self.client.get("/api/materials/")
        self.assertEqual((guest.status_code, guest.json()["detail"]), (503, "Back at noon"))
        self.sign_in(self.student)
        self.assertEqual(self.client.get("/api/dashboard/stats/").status_code, 503)
        self.sign_in(self.admin)
        self.assertEqual(self.client.get("/api/dashboard/stats/").status_code, 200)

    def test_the_status_check_follows_maintenance_mode(self):
        self.assertEqual(self.client.get("/api/status/").status_code, 200)
        self.configure(maintenance_mode=True)

        self.sign_in(self.student)
        self.assertEqual(self.client.get("/api/status/").status_code, 503)
        self.sign_in(self.admin)
        self.assertEqual(self.client.get("/api/status/").status_code, 200)

    def test_maintenance_leaves_sign_in_open(self):
        self.configure(maintenance_mode=True)

        response = self.client.post("/api/auth/login/", {"identifier": "a@example.com", "password": "pass-1234!"},
                                    format="json")
        self.assertEqual(response.status_code, 200)

    def test_a_switched_off_feature_refuses_new_work_only(self):
        self.configure(features_quiz_enabled=False, features_materials_enabled=False)
        self.sign_in(self.student)

        self.assertEqual(self.client.post(QUIZ, {}, format="json").status_code, 503)
        self.assertEqual(self.client.post("/api/materials/upload/", {}).status_code, 503)
        self.assertEqual(self.client.get("/api/quiz/history/").status_code, 200)
        self.assertEqual(self.client.get("/api/materials/").status_code, 200)

    def test_the_daily_limit_stops_the_next_request(self):
        self.configure(quiz_daily_limit=2)

        for _ in range(2):
            self.gate(QUIZ).admit()
        with self.assertRaises(Refused) as refused:
            self.gate(QUIZ).admit()

        self.assertEqual(refused.exception.status, 429)
        self.gate(CHAT).admit()  # chat has its own allowance

    def test_a_failed_request_is_not_counted(self):
        self.configure(quiz_daily_limit=1)
        self.sign_in(self.student)

        for _ in range(2):
            self.assertEqual(self.client.post(QUIZ, {}, format="json").status_code, 400)

        self.assertEqual(DailyUsage.objects.get().count, 0)

    def test_nothing_is_counted_without_a_limit(self):
        self.gate(QUIZ).admit()

        self.assertFalse(DailyUsage.objects.exists())
