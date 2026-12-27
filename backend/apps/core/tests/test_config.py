import os
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.core.config import settings


class ProviderOrderTests(SimpleTestCase):
    def test_the_environment_cannot_reorder_providers(self):
        with patch.dict(os.environ, {"AI_PROVIDER_ORDER": "claude", "AI_PROVIDER_PRIORITY": "gemini"}):
            self.assertEqual(
                settings.provider_list, ["openai", "claude", "gemini", "deepseek", "huggingface"]
            )
