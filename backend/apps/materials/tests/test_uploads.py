"""Uploading, listing and deleting a student's own materials."""

from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.materials.models import Material

UPLOAD_URL = "/api/materials/upload/"


def pdf(name="notes.pdf", content_type="application/pdf", size=16):
    return SimpleUploadedFile(name, b"%PDF".ljust(size, b"0"), content_type=content_type)


@override_settings(SECURE_SSL_REDIRECT=False)
@mock.patch("apps.materials.services._upload_file", return_value="https://files.example/notes.pdf")
class UploadTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(email="ama@example.com", username="ama")

    def upload(self, **fields):
        return self.client.post(UPLOAD_URL, {"title": "Graphs", "file": pdf(), **fields}, format="multipart")

    def test_signed_out_users_cannot_upload(self, store):
        self.assertEqual(self.upload().status_code, 401)
        store.assert_not_called()

    def test_upload_is_saved_and_shows_up_in_an_already_cached_list(self, _store):
        self.assertEqual(self.client.get("/api/materials/").data["count"], 0)
        self.client.force_authenticate(self.user)

        response = self.upload(subject="computing")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Material.objects.get().uploaded_by, self.user)
        self.assertEqual(self.client.get("/api/materials/").data["count"], 1)

    def test_rejects_other_file_types_unknown_subjects_and_big_files(self, store):
        self.client.force_authenticate(self.user)

        for fields in (
            {"file": pdf("notes.txt", "text/plain")},
            {"subject": "astrology"},
            {"file": pdf(size=20 * 1024 * 1024 + 1)},
        ):
            self.assertEqual(self.upload(**fields).status_code, 400)
        store.assert_not_called()

    def test_a_storage_failure_saves_nothing(self, store):
        store.side_effect = RuntimeError("storage is down")
        self.client.force_authenticate(self.user)

        self.assertEqual(self.upload().status_code, 500)
        self.assertFalse(Material.objects.exists())


@override_settings(SECURE_SSL_REDIRECT=False)
class OwnMaterialTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(email="ama@example.com", username="ama")
        self.other = User.objects.create_user(email="kofi@example.com", username="kofi")
        self.material = Material.objects.create(
            uploaded_by=self.owner, title="Graphs", original_filename="notes.pdf",
            file_url="https://files.example/notes.pdf", file_size=10,
        )

    def delete_as(self, user):
        self.client.force_authenticate(user)
        return self.client.delete(f"/api/materials/{self.material.id}/delete/")

    def test_mine_lists_only_my_uploads(self):
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get("/api/materials/mine/").data["results"], [])

        self.client.force_authenticate(self.owner)
        self.assertEqual(len(self.client.get("/api/materials/mine/").data["results"]), 1)

    def test_only_the_owner_or_an_admin_can_delete(self):
        self.assertEqual(self.delete_as(self.other).status_code, 403)
        self.assertTrue(Material.objects.exists())
        self.assertEqual(self.delete_as(self.owner).status_code, 204)
        self.assertFalse(Material.objects.exists())

    def test_an_admin_can_delete_someone_elses_material(self):
        admin = User.objects.create_user(email="a@example.com", username="boss", is_admin=True)

        self.assertEqual(self.delete_as(admin).status_code, 204)
