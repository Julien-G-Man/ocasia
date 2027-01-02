"""The hourly AI limit."""

from unittest.mock import AsyncMock, patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import User

PAYLOAD = {"subject": "Biology", "text": "Cells are the basic unit of every living thing.", "num_cards": 1}


@override_settings(SECURE_SSL_REDIRECT=False)
@patch.dict(SimpleRateThrottle.THROTTLE_RATES, {"ai_generate": "2/hour"})
@patch("apps.flashcards.services.FlashcardService.generate_flashcards", new_callable=AsyncMock, return_value={"cards": []})
class GenerationLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    def generate(self, name):
        user, _ = User.objects.get_or_create(username=name, email=f"{name}@example.com")
        token, _ = Token.objects.get_or_create(user=user)
        return self.client.post(
            "/api/flashcards/generate/", PAYLOAD, content_type="application/json",
            HTTP_AUTHORIZATION=f"Token {token.key}",
        )

    def test_a_user_is_stopped_at_the_limit_without_affecting_others(self, generate):
        self.assertEqual([self.generate("ama").status_code for _ in range(3)], [200, 200, 429])
        self.assertEqual(self.generate("kofi").status_code, 200)
        self.assertEqual(generate.await_count, 3)
