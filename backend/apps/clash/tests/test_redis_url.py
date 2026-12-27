from django.test import SimpleTestCase

from config.redis_url import usable_redis_url


class RedisUrlTests(SimpleTestCase):
    def test_keeps_a_valid_url(self):
        self.assertEqual(usable_redis_url("rediss://default:pw@host:6379"), "rediss://default:pw@host:6379")

    def test_removes_stray_quotes_and_spaces(self):
        self.assertEqual(usable_redis_url(' "redis://host:6379" '), "redis://host:6379")

    def test_ignores_a_url_redis_cannot_parse_without_logging_it(self):
        with self.assertLogs("config.redis_url", "ERROR") as logs:
            self.assertEqual(usable_redis_url("https://secret-host.upstash.io"), "")
        self.assertNotIn("secret-host", logs.output[0])

    def test_unset_is_silent(self):
        with self.assertNoLogs("config.redis_url"):
            self.assertEqual(usable_redis_url(""), "")
