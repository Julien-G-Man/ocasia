from datetime import datetime, timedelta
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.core.cache import cache
from django.test import override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import User
from .services import email_change_tokens, email_verification_tokens, get_uid

REQUEST_URL = "/api/auth/request-password-reset/"
CONFIRM_URL = "/api/auth/confirm-password-reset/"


class _InlineThread:
    def __init__(self, target, args=(), daemon=None):
        self.run = lambda: target(*args)

    def start(self):
        self.run()


@override_settings(FRONTEND_URL="https://app.example", SECURE_SSL_REDIRECT=False)
@mock.patch("apps.accounts.views.threading.Thread", _InlineThread)
@mock.patch("apps.accounts.services._send_email")
class PasswordResetTests(APITestCase):
    def setUp(self):
        cache.clear()  # throttle counters
        self.user = User.objects.create_user(
            email="ama@example.com", username="ama", password="Old-password-123"
        )

    def confirm(self, uid, token):
        return self.client.post(
            CONFIRM_URL, {"uid": uid, "token": token, "new_password": "New-password-456"}
        )

    def test_link_goes_only_to_the_account_email(self, send):
        response = self.client.post(REQUEST_URL, {"email": self.user.email})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.data), {"detail"})
        self.assertEqual(send.call_args.kwargs["to_email"], self.user.email)

        link = next(
            line for line in send.call_args.kwargs["text_body"].splitlines()
            if line.startswith("https://app.example/auth/reset-password?")
        )
        params = {k: v[0] for k, v in parse_qs(urlparse(link).query).items()}
        self.assertEqual(self.confirm(**params).status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("New-password-456"))
        self.assertEqual(self.confirm(**params).status_code, 400)  # works once

    def test_unknown_email_gets_the_same_response(self, send):
        known = self.client.post(REQUEST_URL, {"email": self.user.email})
        send.reset_mock()
        unknown = self.client.post(REQUEST_URL, {"email": "nobody@example.com"})

        self.assertEqual((unknown.status_code, unknown.data), (known.status_code, known.data))
        send.assert_not_called()

    def test_verification_token_cannot_reset_a_password(self, send):
        response = self.confirm(get_uid(self.user), email_verification_tokens.make_token(self.user))

        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Old-password-123"))


@override_settings(FRONTEND_URL="https://app.example", SECURE_SSL_REDIRECT=False)
@mock.patch("apps.accounts.views.threading.Thread", _InlineThread)
@mock.patch("apps.accounts.services._send_email")
class EmailVerificationTests(APITestCase):
    def setUp(self):
        cache.clear()

    def signup(self):
        return self.client.post(
            "/api/auth/signup/",
            {"email": "kofi@example.com", "username": "kofi", "password": "Str0ng-password-1"},
        )

    def emailed_params(self, send):
        link = next(
            line for line in send.call_args.kwargs["text_body"].splitlines()
            if line.startswith("https://app.example/auth/verify-email?")
        )
        return {k: v[0] for k, v in parse_qs(urlparse(link).query).items()}

    def test_signup_emails_the_token_and_does_not_return_it(self, send):
        response = self.signup()

        self.assertEqual(response.status_code, 201)
        self.assertEqual(set(response.data), {"token", "user"})
        self.assertEqual(send.call_args.kwargs["to_email"], "kofi@example.com")

        params = self.emailed_params(send)
        self.client.post("/api/auth/login/", {"identifier": "kofi", "password": "Str0ng-password-1"})
        self.assertEqual(self.client.post("/api/auth/verify-email/", params).status_code, 200)
        self.assertTrue(User.objects.get(username="kofi").is_email_verified)

    def test_resend_does_not_return_the_token(self, send):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.signup().data['token']}")
        send.reset_mock()

        response = self.client.post("/api/auth/resend-verification/")

        self.assertEqual(set(response.data), {"detail"})
        send.assert_called_once()

    def test_profile_update_changes_the_username_but_never_the_email(self, send):
        token = self.signup().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.client.post("/api/auth/verify-email/", self.emailed_params(send))
        send.reset_mock()

        response = self.client.post(
            "/api/profile/update-profile/", {"username": "kofi2", "email": "new@example.com"})

        self.assertEqual(response.status_code, 200)
        user = User.objects.get(username="kofi2")
        self.assertNotEqual(user.email, "new@example.com")
        self.assertTrue(user.is_email_verified)
        send.assert_not_called()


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


STUDY_URL = "/api/profile/study/"


@override_settings(SECURE_SSL_REDIRECT=False)
class StudyProfileTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="kofi@example.com", username="kofi")
        self.client.force_authenticate(self.user)
        self.details = {
            "study_level": "undergraduate", "year_level": 200,
            "graduation_year": User.academic_year() + 3,
            "university": "KNUST", "programme": "  Computer   Science ",
        }

    def test_saves_details_and_level_moves_up_each_academic_year(self):
        response = self.client.post(STUDY_URL, self.details, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["year_level"], 200)
        self.assertEqual(response.data["user"]["programme"], "Computer Science")
        self.assertFalse(response.data["user"]["needs_onboarding"])
        next_year = User.academic_year() + 1
        with mock.patch.object(User, "academic_year", return_value=next_year):
            self.user.refresh_from_db()
            self.assertEqual(self.user.year_level, 300)

    def test_skip_stops_the_prompt_without_saving_details(self):
        response = self.client.post(STUDY_URL, {"skip": True}, format="json")

        self.assertFalse(response.data["user"]["needs_onboarding"])
        self.assertEqual(response.data["user"]["study_level"], "")

    def test_high_school_keeps_no_school_details(self):
        self.client.post(STUDY_URL, {**self.details, "study_level": "high_school"}, format="json")

        self.user.refresh_from_db()
        self.assertEqual((self.user.university, self.user.programme, self.user.year_level), ("", "", None))

    def test_university_student_must_name_university_and_programme(self):
        response = self.client.post(STUDY_URL, {"study_level": "undergraduate"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data), {"university", "programme", "year_level", "graduation_year"})

    def test_longer_programme_stops_at_its_final_level(self):
        start = User.academic_year()
        self.client.post(STUDY_URL, {**self.details, "graduation_year": start + 5}, format="json")
        self.user.refresh_from_db()

        for later, level in ((0, 200), (4, 600), (9, 600)):
            with mock.patch.object(User, "academic_year", return_value=start + later):
                self.assertEqual(self.user.year_level, level)

    def test_rejects_a_graduation_year_that_cannot_match_the_level(self):
        response = self.client.post(
            STUDY_URL, {**self.details, "graduation_year": User.academic_year()}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("graduation_year", response.data)

    def test_rejects_a_taken_username_and_ignores_other_fields(self):
        User.objects.create_user(email="esi@example.com", username="Esi")

        taken = self.client.post(STUDY_URL, {**self.details, "username": "esi"}, format="json")
        self.client.post(STUDY_URL, {**self.details, "is_admin": True}, format="json")

        self.assertEqual(taken.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual((self.user.username, self.user.is_admin), ("kofi", False))


CHANGE_URL = "/api/profile/email/"
CONFIRM_CHANGE_URL = "/api/auth/confirm-email-change/"


@override_settings(FRONTEND_URL="https://app.example", SECURE_SSL_REDIRECT=False)
@mock.patch("apps.accounts.views.threading.Thread", _InlineThread)
@mock.patch("apps.accounts.services._send_email")
class EmailChangeTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            email="ama@example.com", username="ama", password="Old-password-123",
            is_email_verified=True, google_sub="google-1",
        )
        self.token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")

    def ask(self, email="new@example.com", password="Old-password-123"):
        return self.client.post(CHANGE_URL, {"email": email, "password": password})

    def mailed(self, send):
        return [call.kwargs["to_email"] for call in send.call_args_list]

    def link(self, send):
        body = next(c.kwargs["text_body"] for c in send.call_args_list if "confirm-email-change" in c.kwargs["text_body"])
        url = next(word for word in body.split() if "confirm-email-change" in word)
        return {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}

    def confirm(self, params):
        self.client.credentials()
        return self.client.post(CONFIRM_CHANGE_URL, params)

    def test_confirming_moves_the_account_and_signs_everyone_out(self, send):
        response = self.ask()

        self.assertEqual(response.data["user"]["email"], "ama@example.com")
        self.assertEqual(response.data["user"]["pending_email"], "new@example.com")
        self.assertEqual(sorted(self.mailed(send)), ["ama@example.com", "new@example.com"])
        link = self.link(send)
        self.assertEqual(self.confirm(link).status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual((self.user.email, self.user.pending_email, self.user.google_sub), ("new@example.com", "", None))
        self.assertTrue(self.user.is_email_verified)
        self.assertFalse(Token.objects.filter(user=self.user).exists())
        self.assertEqual(self.confirm(link).status_code, 400)

    def test_needs_the_password(self, send):
        response = self.ask(password="wrong-password")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.mailed(send), [])

    def test_a_taken_address_looks_the_same_but_gets_no_link(self, send):
        User.objects.create_user(email="new@example.com", username="other")

        response = self.ask()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.mailed(send), ["ama@example.com"])

    def test_address_taken_while_waiting(self, send):
        self.ask()
        link = self.link(send)
        User.objects.create_user(email="new@example.com", username="other")

        response = self.confirm(link)

        self.assertEqual(response.data["detail"], "That address is no longer available.")

    def test_unverified_old_address_gets_no_warning(self, send):
        User.objects.filter(pk=self.user.pk).update(is_email_verified=False)
        self.user.refresh_from_db()
        self.client.force_authenticate(self.user)

        self.ask()

        self.assertEqual(self.mailed(send), ["new@example.com"])

    def test_link_dies_on_cancel_newer_request_password_change_and_after_an_hour(self, send):
        def fresh_link():
            send.reset_mock()
            self.ask()
            return self.link(send)

        cancelled = fresh_link()
        self.client.delete(CHANGE_URL)
        self.assertEqual(self.client.post(CONFIRM_CHANGE_URL, cancelled).status_code, 400)

        older = fresh_link()
        send.reset_mock()
        self.ask("newer@example.com")
        self.assertEqual(self.client.post(CONFIRM_CHANGE_URL, older).status_code, 400)

        late = fresh_link()
        later = datetime.now() + timedelta(hours=1, minutes=1)
        with mock.patch.object(email_change_tokens, "_now", return_value=later):
            self.assertEqual(self.client.post(CONFIRM_CHANGE_URL, late).status_code, 400)

        cache.clear()
        before_password = fresh_link()
        changed = self.client.post("/api/auth/change-password/", {
            "old_password": "Old-password-123", "new_password": "N3w-password-456",
            "confirm_password": "N3w-password-456",
        })
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.confirm(before_password).status_code, 400)

