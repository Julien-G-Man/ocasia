"""Plain text from uploaded files. Every service that reads a document uses these."""

import io
import os
import re

import docx
import PyPDF2

try:
    import pdfplumber
except Exception:  # optional dependency
    pdfplumber = None


def clean_text(text: str) -> str:
    """Remove the control characters extraction leaves behind, keeping lines and symbols as they are."""
    # Some PDFs yield null characters, which DRF and Postgres both refuse.
    # A soft hyphen only marks where a word may break, so it is dropped rather than spaced.
    text = (text or "").replace("\x00", "").replace("\u00ad", "").replace("\r\n", "\n").replace("\r", "\n")
    # The zero-width joiners aren't "printable", but some scripts and emoji need them.
    text = "".join(ch if ch in "\n\t\u200c\u200d" or ch.isprintable() else " " for ch in text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _pypdf_pages(data: bytes):
    for page in PyPDF2.PdfReader(io.BytesIO(data)).pages:
        yield page.extract_text() or ""


def _pdfplumber_pages(data: bytes):
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            yield page.extract_text() or ""


def extract_pdf_text(data: bytes, *, prefer_pdfplumber: bool = False) -> str:
    """Try one PDF reader, then the other if it finds nothing. "" if neither can read the file.

    If both fail part way through, the pages read before the failure are returned.
    """
    readers = [_pypdf_pages] + ([_pdfplumber_pages] if pdfplumber else [])
    if prefer_pdfplumber:
        readers.reverse()
    partial = ""
    for reader in readers:
        pages = []
        try:
            for text in reader(data):
                pages.append(text)
        except Exception:
            partial = partial or clean_text("\n".join(pages))
            continue
        text = clean_text("\n".join(pages))
        if text:
            return text
    return partial


def extract_file_text(file) -> str:
    """Text of an uploaded PDF, DOCX, PPTX or TXT file."""
    file_ext = os.path.splitext((file.name or "").lower())[1]
    file.seek(0)
    data = file.read()

    if file_ext == ".pdf":
        return extract_pdf_text(data)
    if file_ext == ".docx":
        text = "\n".join(para.text for para in docx.Document(io.BytesIO(data)).paragraphs)
    elif file_ext == ".pptx":
        from pptx import Presentation

        text = "\n".join(
            shape.text
            for slide in Presentation(io.BytesIO(data)).slides
            for shape in slide.shapes
            if hasattr(shape, "text") and shape.text
        )
    elif file_ext == ".txt":
        text = data.decode("utf-8", errors="ignore")
    else:
        raise ValueError(f"Unsupported file format: {file_ext or 'unknown'}")
    return clean_text(text)
