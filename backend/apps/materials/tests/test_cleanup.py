"""Cleaning up stored files: the orphan command and the admin panel."""

import os
import tempfile
import time
from io import StringIO
from unittest import mock

from django.contrib.admin.sites import site
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import CommandError, call_command
from django.test import RequestFactory, TestCase, override_settings

from apps.accounts.models import User
from apps.materials.models import Material
from apps.materials.services import MaterialService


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

    def test_soft_delete_takes_effect_on_an_already_cached_list(self):
        self.material(self.store("a.pdf"))
        self.assertEqual(MaterialService.browse("", "", 1)["count"], 1)

        self.admin.soft_delete(self.request, Material.objects.all())

        self.assertEqual(MaterialService.browse("", "", 1)["count"], 0)
