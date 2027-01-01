from unittest import mock

from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User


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
        self.client.post(STUDY_URL, self.details, format="json")

        response = self.client.post(STUDY_URL, {**self.details, "study_level": "high_school"}, format="json")

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.study_level, "high_school")
        self.assertEqual((self.user.graduation_year, self.user.programme_years), (None, None))
        self.assertEqual((self.user.university, self.user.programme, self.user.year_level), ("", "", None))

    def test_a_late_skip_does_not_undo_saved_details(self):
        stale = User.objects.get(pk=self.user.pk)
        self.client.post(STUDY_URL, self.details, format="json")
        self.client.force_authenticate(stale)

        self.client.post(STUDY_URL, {"skip": True}, format="json")

        self.user.refresh_from_db()
        self.assertEqual(self.user.programme, "Computer Science")

    def test_saved_graduation_details_stay_valid_after_the_year_passes(self):
        start = User.academic_year()
        details = {**self.details, "year_level": 400, "graduation_year": start + 1}
        self.client.post(STUDY_URL, details, format="json")

        with mock.patch.object(User, "academic_year", return_value=start + 1):
            response = self.client.post(STUDY_URL, {**details, "programme": "Statistics"}, format="json")

        self.assertEqual(response.status_code, 200, response.data)

    def test_rejects_a_programme_longer_than_six_years(self):
        response = self.client.post(
            STUDY_URL, {**self.details, "graduation_year": User.academic_year() + 6}, format="json")

        self.assertEqual(response.status_code, 400)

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
