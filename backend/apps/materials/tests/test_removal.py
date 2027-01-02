"""Soft-deleted materials and counting downloads."""

from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.materials.models import Material
from apps.materials.services import MaterialService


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
