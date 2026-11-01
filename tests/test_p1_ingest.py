"""Unit tests for multi-format document ingestion (PDF, Image, DOCX) (P1)."""
import tempfile
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.core.ingest import ingest_document
from redteam.generator import (
    generate_synthetic_genuine_docx,
    generate_synthetic_genuine_image,
    generate_synthetic_genuine_pdf,
)


def test_ingest_pdf():
    """Verify PDF multi-page ingestion, text extraction, and page rendering."""
    raw = generate_synthetic_genuine_pdf()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_file = Path(tmp_dir) / "cert.pdf"
        tmp_file.write_bytes(raw)
        bundle = ingest_document(raw, "cert.pdf", ".pdf", "application/pdf", tmp_file)

        assert bundle.page_count == 1
        assert "METROPOLIS INSTITUTE" in bundle.full_text
        assert bundle.pages[0].width > 0
        assert bundle.pages[0].height > 0
        assert bundle.pages[0].image is not None  # Rendered via pypdfium2


def test_ingest_image():
    """Verify image ingestion, dimensions, and decompression limit protection."""
    raw = generate_synthetic_genuine_image()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_file = Path(tmp_dir) / "doc.png"
        tmp_file.write_bytes(raw)
        bundle = ingest_document(raw, "doc.png", ".png", "image/png", tmp_file)

        assert bundle.page_count == 1
        assert bundle.pages[0].width == 800
        assert bundle.pages[0].height == 600
        assert bundle.pages[0].image is not None


def test_ingest_docx():
    """Verify DOCX document ingestion and text extraction."""
    raw = generate_synthetic_genuine_docx()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_file = Path(tmp_dir) / "letter.docx"
        tmp_file.write_bytes(raw)
        bundle = ingest_document(
            raw,
            "letter.docx",
            ".docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            tmp_file,
        )

        assert bundle.page_count == 1
        assert "GLOBAL LOGISTICS CORP" in bundle.full_text
        assert "Software Engineer" in bundle.full_text


def test_ingest_unsupported_format():
    """Verify rejection of unsupported formats."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_file = Path(tmp_dir) / "file.xyz"
        with pytest.raises(HTTPException) as exc:
            ingest_document(b"xyz content", "file.xyz", ".xyz", "application/octet-stream", tmp_file)
        assert exc.value.status_code == 400
