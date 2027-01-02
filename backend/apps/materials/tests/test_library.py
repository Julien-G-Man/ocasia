"""The public library: browsing, opening, downloading and extracting materials."""

from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.materials.models import Material

LIST_URL = "/api/materials/"


def make_material(user, title, subject="computing", filename="notes.pdf", **extra):
    return Material.objects.create(
        uploaded_by=user, title=title, subject=subject, original_filename=filename,
        file_url=f"https://files.example/{filename}", file_size=2048, **extra,
    )


def fetched(content=b"%PDF-1.4 data", status=200, content_type="application/pdf"):
    return mock.Mock(
        status_code=status, content=content, text=content.decode(errors="ignore"),
        headers={"content-type": content_type},
    )


@override_settings(SECURE_SSL_REDIRECT=False)
class BrowseTests(APITestCase):
    def setUp(self):
        cache.clear()  # the list is cached
        self.user = User.objects.create_user(email="ama@example.com", username="ama")

    def titles(self, **params):
        response = self.client.get(LIST_URL, params)
        self.assertEqual(response.status_code, 200)
        return {material["title"] for material in response.data["materials"]}

    def test_anyone_can_browse_and_hidden_materials_are_left_out(self):
        make_material(self.user, "Graphs")
        make_material(self.user, "Removed", is_active=False)

        self.assertEqual(self.titles(), {"Graphs"})

    def test_searches_title_description_and_uploader_and_filters_by_subject(self):
        kofi = User.objects.create_user(email="kofi@example.com", username="kofi")
        make_material(self.user, "Graphs", description="Shortest paths")
        make_material(kofi, "Torts", subject="law")

        self.assertEqual(self.titles(q="graph"), {"Graphs"})
        self.assertEqual(self.titles(q="shortest"), {"Graphs"})
        self.assertEqual(self.titles(q="kofi"), {"Torts"})
        self.assertEqual(self.titles(subject="LAW"), {"Torts"})

    def test_pages_of_twelve_and_a_bad_page_number_means_the_first(self):
        for n in range(13):
            make_material(self.user, f"Note {n}")

        first = self.client.get(LIST_URL, {"page": "abc"}).data
        second = self.client.get(LIST_URL, {"page": 2}).data

        self.assertEqual((first["count"], first["total_pages"]), (13, 2))
        self.assertEqual((len(first["materials"]), len(second["materials"])), (12, 1))
        self.assertEqual([s["value"] for s in first["subjects"]], ["computing"])

    def test_detail_shows_the_uploader_and_a_readable_size(self):
        material = make_material(self.user, "Graphs")

        data = self.client.get(f"{LIST_URL}{material.id}/").data

        self.assertEqual((data["uploader_username"], data["file_size_display"]), ("ama", "2.0 KB"))
        self.assertEqual(self.client.get(f"{LIST_URL}999999/").status_code, 404)


@override_settings(SECURE_SSL_REDIRECT=False)
@mock.patch.dict("os.environ", {"STORAGE_BACKEND": "local"})
@mock.patch("httpx.Client.get")
class DownloadAndExtractTests(APITestCase):
    def setUp(self):
        user = User.objects.create_user(email="ama@example.com", username="ama")
        self.material = make_material(user, "Graphs")

    def post(self, action, material=None):
        return self.client.post(f"{LIST_URL}{(material or self.material).id}/{action}/")

    def test_download_counts_and_returns_the_link(self, get):
        get.return_value = fetched()

        response = self.post("download")

        self.assertEqual(response.data, {"file_url": self.material.file_url})
        self.material.refresh_from_db()
        self.assertEqual(self.material.download_count, 1)

    @mock.patch("apps.materials.services.extract_pdf_text", return_value="Dijkstra " * 10_000)
    def test_extract_returns_capped_text_with_the_subject_name(self, _text, get):
        get.return_value = fetched()

        data = self.post("extract").data

        self.assertEqual((data["subject"], data["title"]), ("Computing", "Graphs"))
        self.assertEqual(len(data["text"]), 50_000)

    def test_extract_refuses_other_file_types_without_fetching(self, get):
        material = make_material(self.material.uploaded_by, "Slides", filename="slides.pptx")

        self.assertEqual(self.post("extract", material).status_code, 400)
        get.assert_not_called()

    def test_extract_reports_a_file_that_is_not_a_pdf(self, get):
        get.return_value = fetched(b'{"error": "Resource not found"}', content_type="application/json")

        self.assertEqual(self.post("extract").status_code, 502)

    @mock.patch("apps.materials.services.extract_pdf_text", return_value="")
    def test_extract_reports_a_scanned_pdf(self, _text, get):
        get.return_value = fetched()

        self.assertEqual(self.post("extract").status_code, 422)
