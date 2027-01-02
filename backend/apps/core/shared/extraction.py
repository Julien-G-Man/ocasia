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
    text = (text or "").replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(ch if ch in "\n\t" or ch.isprintable() else " " for ch in text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _pypdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() or "" for page in PyPDF2.PdfReader(io.BytesIO(data)).pages)


def _pdfplumber_text(data: bytes) -> str:
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def extract_pdf_text(data: bytes, *, prefer_pdfplumber: bool = False) -> str:
    """Try one PDF reader, then the other if it finds nothing. "" if neither can read the file."""
    readers = [_pypdf_text] + ([_pdfplumber_text] if pdfplumber else [])
    if prefer_pdfplumber:
        readers.reverse()
    for reader in readers:
        try:
            text = clean_text(reader(data))
        except Exception:
            continue
        if text:
            return text
    return ""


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
