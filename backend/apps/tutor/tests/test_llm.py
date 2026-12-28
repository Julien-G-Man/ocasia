from django.test import SimpleTestCase, override_settings
from langchain_core.messages import HumanMessage

from apps.tutor.agent.llm import build_chat_model


class ChatModelRequestTests(SimpleTestCase):
    @override_settings(OPENAI_API_KEY="test-key", TUTOR_MODEL="gpt-5.6-luna", TUTOR_TEMPERATURE=0.3)
    def test_keeps_the_temperature_with_reasoning_off(self):
        model = build_chat_model.__wrapped__()  # skip the cache: these settings are temporary

        payload = model._get_request_payload([HumanMessage(content="Hi")])

        self.assertEqual(payload["reasoning_effort"], "none")
        self.assertEqual(payload["extra_body"], {"temperature": 0.3})
        self.assertIn("messages", payload)  # Chat Completions, not the Responses API
