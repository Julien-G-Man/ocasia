"""Cleaning up stored files: the orphan command and the admin panel."""

import os
import tempfile
import time
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.admin.sites import site
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import CommandError, call_command
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.materials.helpers import _stored_key
from apps.materials.models import Material
from apps.materials.services import MaterialError, MaterialService


class StorageTestCase(TestCase):
    """Local storage only: a developer's .env may point at real Cloudinary."""

    def setUp(self):
        cache.clear()
        backend = mock.patch.dict(os.environ, {"STORAGE_BACKEND": "local"})
        backend.start()
        self.addCleanup(backend.stop)
        # Any call that still reaches Cloudinary fails the test.
        for target in ("cloudinary.api.resources", "cloudinary.uploader.destroy"):
            blocked = mock.patch(target, side_effect=AssertionError("test reached Cloudinary"))
            blocked.start()
            self.addCleanup(blocked.stop)
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = User.objects.create_user(email="ama@example.com", username="ama")

    def store(self, name, hours_old=2):
        path = default_storage.save(f"materials/1/{name}", ContentFile(b"%PDF"))
        written = time.time() - hours_old * 3600
        os.utime(default_storage.path(path), (written, written))
        return path

    def material(self, path, **extra):
        return Material.objects.create(
            uploaded_by=self.user, title="Graphs", original_filename="a.pdf",
            file_url=f"/media/{path}", file_size=4, **extra,
        )

    def clean(self, *args):
        out = StringIO()
        call_command("clean_orphaned_material_files", *args, stdout=out)
        return out.getvalue()


class OrphanCommandTests(StorageTestCase):
    def test_lists_by_default_and_deletes_only_orphans_when_asked(self):
        kept = self.store("kept.pdf")
        hidden = self.store("hidden.pdf")
        orphan = self.store("orphan.pdf")
        just_uploaded = self.store("new.pdf", hours_old=0)
        self.material(kept)
        self.material(hidden, is_active=False)

        self.assertIn(orphan, self.clean())
        self.assertTrue(default_storage.exists(orphan))

        self.clean("--delete")

        self.assertFalse(default_storage.exists(orphan))
        for path in (kept, hidden, just_uploaded):
            self.assertTrue(default_storage.exists(path))

    def test_refuses_to_delete_when_the_database_knows_none_of_the_files(self):
        path = self.store("someones.pdf")

        with self.assertRaises(CommandError):
            self.clean("--delete")
        self.assertTrue(default_storage.exists(path))


class AdminPanelTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.admin = site._registry[Material]
        self.request = RequestFactory().post("/")

    def test_deleting_one_or_many_removes_the_files(self):
        one, many = self.store("one.pdf"), self.store("many.pdf")

        self.admin.delete_model(self.request, self.material(one))
        self.material(many)
        self.admin.delete_queryset(self.request, Material.objects.all())

        self.assertFalse(default_storage.exists(one) or default_storage.exists(many))
        self.assertFalse(Material.objects.exists())

    @mock.patch("apps.materials.services._delete_file", side_effect=RuntimeError("storage is down"))
    def test_materials_whose_files_cannot_be_removed_are_kept(self, _delete):
        material = self.material(self.store("one.pdf"))

        with mock.patch.object(self.admin, "message_user") as warn:
            self.admin.delete_model(self.request, material)
            self.admin.delete_queryset(self.request, Material.objects.all())

        self.assertTrue(Material.objects.filter(id=material.id).exists())
        self.assertEqual(warn.call_count, 2)
        response = self.admin.response_delete(self.request, material.title, material.id)
        self.assertEqual(response.status_code, 302)

    def test_a_file_another_material_uses_is_kept(self):
        shared = self.store("shared.pdf")
        first, second = self.material(shared), self.material(shared, is_active=False)

        MaterialService(self.user).delete(first.id)
        self.assertTrue(default_storage.exists(shared))

        self.admin.delete_queryset(self.request, Material.objects.filter(id=second.id))
        self.assertFalse(default_storage.exists(shared))

    def test_deleting_every_material_that_shares_a_file_removes_it(self):
        shared = self.store("shared.pdf")
        self.material(shared), self.material(shared)

        self.admin.delete_queryset(self.request, Material.objects.all())

        self.assertFalse(default_storage.exists(shared))

    def test_soft_delete_takes_effect_on_an_already_cached_list(self):
        self.material(self.store("a.pdf"))
        self.assertEqual(MaterialService.browse("", "", 1)["count"], 1)

        self.admin.soft_delete(self.request, Material.objects.all())

        self.assertEqual(MaterialService.browse("", "", 1)["count"], 0)


class CloudinaryKeyTests(TestCase):
    def test_a_url_with_or_without_a_version_names_the_same_file(self):
        base = "https://res.cloudinary.com/demo/raw/upload"
        for url in (f"{base}/v17/lamla/dev/materials/1/a.pdf", f"{base}/lamla/dev/materials/1/a.pdf"):
            self.assertEqual(_stored_key(url), "lamla/dev/materials/1/a.pdf")


@mock.patch.dict(os.environ, {"STORAGE_BACKEND": "cloudinary"})
@mock.patch("apps.materials.services._list_stored_files")
@mock.patch("apps.materials.services._delete_key")
class SharedFolderTests(TestCase):
    def test_nothing_is_deleted_unless_the_environment_is_named(self, delete, stored):
        old = timezone.now() - timedelta(days=1)
        stored.return_value = {"lamla/dev/materials/1/a.pdf": old, "lamla/dev/materials/1/b.pdf": old}
        Material.objects.create(
            title="Graphs", original_filename="a.pdf", file_size=4,
            file_url="https://res.cloudinary.com/demo/raw/upload/v1/lamla/dev/materials/1/a.pdf",
        )

        with mock.patch.dict(os.environ, {"ENVIRONMENT": ""}), self.assertRaises(MaterialError):
            MaterialService.orphaned_files(delete=True)
        delete.assert_not_called()

        with mock.patch.dict(os.environ, {"ENVIRONMENT": "production"}):
            MaterialService.orphaned_files(delete=True)
        delete.assert_called_once_with("lamla/dev/materials/1/b.pdf", True)
