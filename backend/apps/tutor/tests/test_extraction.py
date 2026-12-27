"""Uploads the tutor page offers must be readable by the tutor."""

import io

import docx
from django.test import SimpleTestCase

from apps.tutor.rag_indexing import extract_documents


class DocxExtractionTests(SimpleTestCase):
    def test_reads_paragraphs_and_tables(self):
        word = docx.Document()
        word.add_paragraph("Osmosis moves water.")
        table = word.add_table(rows=1, cols=2)
        table.rows[0].cells[0].text = "Solute"
        table.rows[0].cells[1].text = "Salt"
        buffer = io.BytesIO()
        word.save(buffer)

        [document] = extract_documents(buffer.getvalue(), "notes.DOCX")

        self.assertEqual(document.page_content, "Osmosis moves water.\nSolute | Salt")
