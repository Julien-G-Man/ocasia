"""Quiz experience ratings."""

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.dashboard.models import QuizExperienceRating

URL = "/api/dashboard/quiz-feedback/"


@override_settings(SECURE_SSL_REDIRECT=False)
class AnonymousFeedbackTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_a_visitor_can_rate_and_change_the_rating(self):
        first = self.client.post(URL, {"rating": 2}, format="json")
        self.assertEqual((first.status_code, QuizExperienceRating.objects.get().rating), (200, 2))
        saved = self.client.post(URL, {"rating": 5}, format="json")

        self.assertEqual((saved.status_code, saved.data["total_ratings"]), (200, 1))
        self.assertEqual(self.client.get(URL).data["user_rating"], 5)
        self.assertEqual(QuizExperienceRating.objects.count(), 1)
