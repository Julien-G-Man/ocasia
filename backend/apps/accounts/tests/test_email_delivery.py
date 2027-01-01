from unittest import mock

from django.test import SimpleTestCase, override_settings

from apps.accounts.services import EmailDeliveryError, _send_email


@override_settings(BREVO_API_KEY="test-key", DEFAULT_FROM_EMAIL="Ocasia <no-reply@ocasia.example>")
@mock.patch("apps.accounts.services.requests.post")
class BrevoTests(SimpleTestCase):
    def send(self):
        _send_email("Hi", "ama@example.com", "<p>Hi</p>", "Hi")

    def test_splits_the_sender_into_name_and_address(self, post):
        post.return_value.status_code = 201

        self.send()

        self.assertEqual(
            post.call_args.kwargs["json"]["sender"],
            {"name": "Ocasia", "email": "no-reply@ocasia.example"},
        )

    def test_a_rejected_email_raises(self, post):
        post.return_value.status_code = 400

        with self.assertRaises(EmailDeliveryError):
            self.send()

    @override_settings(BREVO_API_KEY=None, DEBUG=False)
    def test_without_a_key_outside_debug_it_raises(self, post):
        with self.assertRaises(EmailDeliveryError):
            self.send()
        post.assert_not_called()
