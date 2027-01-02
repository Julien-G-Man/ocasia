"""Soft-deleted materials, deleting files from storage, and counting downloads."""

import os
import tempfile
from unittest import mock

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.materials.models import Material
from apps.materials.services import MaterialService

CLOUD_URL = "https://res.cloudinary.com/demo/raw/upload/v17/lamla/dev/materials/2/my%20notes_ab1.pdf"


def make_material(user, file_url="https://files.example/notes.pdf", **extra):
    return Material.objects.create(
        uploaded_by=user, title="Graphs", original_filename="notes.pdf",
        file_url=file_url, file_size=10, **extra,
    )


@override_settings(SECURE_SSL_REDIRECT=False)
class SoftDeletedTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(email="ama@example.com", username="ama")
        self.material = make_material(self.user, is_active=False, subject="law")

    def test_cannot_be_opened_downloaded_or_extracted(self):
        url = f"/api/materials/{self.material.id}/"

        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url + "download/").status_code, 404)
        self.assertEqual(self.client.post(url + "extract/").status_code, 404)

    def test_does_not_add_its_subject_to_the_filter(self):
        self.assertEqual(self.client.get("/api/materials/").data["subjects"], [])

    def test_can_still_be_deleted_by_its_owner(self):
        self.client.force_authenticate(self.user)

        self.assertEqual(self.client.delete(f"/api/materials/{self.material.id}/delete/").status_code, 204)


@override_settings(SECURE_SSL_REDIRECT=False)
class StoredFileTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(email="ama@example.com", username="ama")
        self.client.force_authenticate(self.user)

    def delete(self, material):
        return self.client.delete(f"/api/materials/{material.id}/delete/")

    def test_deleting_removes_a_local_file(self):
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            path = default_storage.save("materials/1/notes.pdf", ContentFile(b"%PDF"))
            material = make_material(self.user, file_url=f"/media/{path}")

            self.assertEqual(self.delete(material).status_code, 204)
            self.assertFalse(os.path.exists(os.path.join(media, path)))

    @mock.patch("cloudinary.uploader.destroy", return_value={"result": "ok"})
    def test_deleting_removes_a_cloudinary_file(self, destroy):
        self.assertEqual(self.delete(make_material(self.user, file_url=CLOUD_URL)).status_code, 204)

        destroy.assert_called_once_with(
            "lamla/dev/materials/2/my notes_ab1.pdf", resource_type="raw", invalidate=True,
        )

    @mock.patch("cloudinary.uploader.destroy", side_effect=RuntimeError("storage is down"))
    def test_the_material_is_kept_if_its_file_cannot_be_removed(self, _destroy):
        material = make_material(self.user, file_url=CLOUD_URL)

        self.assertEqual(self.delete(material).status_code, 502)
        self.assertTrue(Material.objects.filter(id=material.id).exists())


class DownloadCountTests(APITestCase):
    def test_a_download_made_in_the_meantime_is_not_lost(self):
        user = User.objects.create_user(email="ama@example.com", username="ama")
        stale = make_material(user)
        Material.objects.filter(id=stale.id).update(download_count=5)  # someone else's download

        with mock.patch("apps.materials.services._get_material", return_value=stale), \
                mock.patch("apps.materials.services._working_url", return_value=stale.file_url):
            MaterialService.download(stale.id)

        stale.refresh_from_db()
        self.assertEqual(stale.download_count, 6)
