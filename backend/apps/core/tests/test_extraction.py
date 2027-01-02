"""Reading uploaded files: the shared text extraction and each service's endpoint."""

from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.shared.extraction import clean_text, extract_file_text, extract_pdf_text

SERVICES = ("quiz", "flashcards", "clash")


class ExtractionTests(SimpleTestCase):
    def test_drops_null_characters(self):
        # Some PDFs yield them, and DRF then rejects the text when it is submitted.
        upload = SimpleUploadedFile("notes.txt", b"cell\x00 biology\x00")

        self.assertEqual(extract_file_text(upload), "cell biology")

    def test_keeps_symbols_and_indentation(self):
        self.assertEqual(clean_text("x\u00b2 + y\x01\r\n    indented\n\n\n\nend"),
                         "x\u00b2 + y \n    indented\n\nend")

    def test_keeps_joiners_and_mends_words_split_by_soft_hyphens(self):
        joined = "\u0645\u06cc\u200c\u0631\u0648\u0645 \U0001f469\u200d\U0001f4bb"

        self.assertEqual(clean_text(joined), joined)
        self.assertEqual(clean_text("photo\u00adsynthesis"), "photosynthesis")

    def test_keeps_the_pages_read_before_a_broken_one(self):
        def page(text):
            return mock.Mock(**{"extract_text.return_value": text})

        broken = mock.Mock(**{"extract_text.side_effect": ValueError("bad page")})
        with mock.patch("PyPDF2.PdfReader", return_value=mock.Mock(pages=[page("First page"), broken])), \
                mock.patch("apps.core.shared.extraction.pdfplumber", None):
            self.assertEqual(extract_pdf_text(b"%PDF"), "First page")

    def test_prefers_a_complete_reading_over_a_partial_one(self):
        def partial(_data):
            yield "Half"
            raise ValueError("bad page")

        def complete(_data):
            yield "All"
            yield "of it"

        with mock.patch("apps.core.shared.extraction._pypdf_pages", partial), \
                mock.patch("apps.core.shared.extraction._pdfplumber_pages", complete):
            self.assertEqual(extract_pdf_text(b"%PDF"), "All\nof it")


@override_settings(SECURE_SSL_REDIRECT=False)
class ExtractTextEndpointTests(TestCase):
    def setUp(self):
        cache.clear()
        user = User.objects.create_user(username="ama", email="ama@example.com", password="pw-12345678")
        self.client_ = APIClient()
        self.client_.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=user).key}")

    def _post(self, client, service, content=b"Cells divide."):
        upload = SimpleUploadedFile("notes.txt", content)
        return client.post(f"/api/{service}/ajax-extract-text/", {"slide_file": upload}, format="multipart")

    def test_each_service_reads_the_file_and_logs_under_its_own_name(self):
        for service in SERVICES:
            with self.subTest(service=service), self.assertLogs(f"apps.{service}.extraction", "INFO") as logs:
                response = self._post(self.client_, service)

                self.assertEqual(response.json(), {"text": "Cells divide."})
                self.assertIn("file='notes.txt'", logs.output[0])
                self.assertIn("user=ama@example.com", logs.output[0])

    def test_signing_in_is_required(self):
        for service in SERVICES:
            with self.subTest(service=service):
                self.assertEqual(self._post(APIClient(), service).status_code, 401)

    def test_an_empty_file_is_refused_with_a_message(self):
        response = self._post(self.client_, "clash", b"   ")

        self.assertEqual(response.status_code, 400)
        self.assertIn("No text could be extracted", response.json()["error"])
