from django.test import SimpleTestCase

from config.env_values import strip_env_values


class StripEnvValuesTests(SimpleTestCase):
    def test_removes_the_whitespace_pasted_around_a_value(self):
        environ = {"OPENAI_API_KEY": "sk-test\n", "HOST": "  db.example \r\n", "NAME": "My App"}
        strip_env_values(environ)
        self.assertEqual(environ, {"OPENAI_API_KEY": "sk-test", "HOST": "db.example", "NAME": "My App"})
