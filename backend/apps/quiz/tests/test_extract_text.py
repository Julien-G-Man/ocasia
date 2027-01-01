"""Text pulled out of uploaded files."""

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase

from apps.quiz.utils.extract_text import extract_file_text


class ExtractTextTests(SimpleTestCase):
    def test_drops_null_characters(self):
        # Some PDFs yield them, and DRF then rejects the text when it is submitted.
        upload = SimpleUploadedFile("notes.txt", b"cell\x00 biology\x00")

        self.assertEqual(extract_file_text(upload), "cell biology")
