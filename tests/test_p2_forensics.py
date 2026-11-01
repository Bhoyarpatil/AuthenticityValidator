"""Unit tests for file & PDF forensics, revisions, and Time-Travel (P2, C3)."""
import tempfile
from pathlib import Path

from app.checks.docx_checks import DocxRevisionCheck
from app.checks.file_meta import FileMetadataCheck
from app.checks.pdf_timetravel import PdfTimeTravelCheck
from app.core.ingest import ingest_document
from redteam.generator import (
    generate_synthetic_genuine_docx,
    generate_synthetic_genuine_pdf,
    generate_tampered_metadata,
    generate_tampered_post_sign_resave,
)


def test_pdf_metadata_forensics():
    """Verify detection of suspicious online editor metadata and date paradoxes."""
    gen_raw = generate_synthetic_genuine_pdf()
    tampered_raw = generate_tampered_metadata(gen_raw)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_file = Path(tmp_dir) / "tampered.pdf"
        tmp_file.write_bytes(tampered_raw)
        bundle = ingest_document(tampered_raw, "tampered.pdf", ".pdf", "application/pdf", tmp_file)

        check = FileMetadataCheck()
        findings = check.run(bundle, {})

        # Should flag either suspicious producer or date paradox
        assert any(
            f.id in ("file_meta_suspicious_producer", "file_meta_date_paradox")
            for f in findings
        )


def test_pdf_time_travel_reconstruction():
    """Verify PDF Time-Travel incremental revision parsing (C3)."""
    gen_raw = generate_synthetic_genuine_pdf()
    multi_rev_raw = generate_tampered_post_sign_resave(gen_raw)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_file = Path(tmp_dir) / "timetravel.pdf"
        tmp_file.write_bytes(multi_rev_raw)
        bundle = ingest_document(multi_rev_raw, "timetravel.pdf", ".pdf", "application/pdf", tmp_file)

        check = PdfTimeTravelCheck()
        findings = check.run(bundle, {})

        # Multiple revisions must be detected
        assert any("rev" in f.id or f.severity.value in ("INFO", "MEDIUM", "HIGH") for f in findings)


def test_docx_revisions():
    """Verify DOCX inspection handles genuine unrevised documents without false alarms."""
    docx_raw = generate_synthetic_genuine_docx()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_file = Path(tmp_dir) / "letter.docx"
        tmp_file.write_bytes(docx_raw)
        bundle = ingest_document(docx_raw, "letter.docx", ".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", tmp_file)

        check = DocxRevisionCheck()
        findings = check.run(bundle, {})
        # Genuine letter should have no unaccepted track changes
        assert not any(f.id == "docx_revisions_unaccepted_track_changes" for f in findings)
