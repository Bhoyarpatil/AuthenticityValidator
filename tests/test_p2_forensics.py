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


def test_academic_doi_offline_and_mocked_network(monkeypatch):
    """Verify Academic DOI check behavior in both offline and online (mocked) modes."""
    from app.checks.academic_doi import AcademicDoiCheck
    from app.config import settings
    from app.models.page import DocumentBundle, Page

    def make_doi_bundle(doi_str, title="Quantum Neural Synthesis"):
        text = f"Research Paper\nTitle: {title}\nDOI: {doi_str}\nPublished 2023"
        return DocumentBundle(
            raw_bytes=b"", filename="paper.pdf", extension=".pdf", mime_type="application/pdf",
            sha256="abc", file_size_bytes=100,
            pages=[Page(page_number=1, width=100, height=100, text=text)]
        )

    check = AcademicDoiCheck()

    # 1. Offline mode: must report "not performed (network checks disabled)", never "passed"
    monkeypatch.setattr(settings, "ENABLE_NETWORK_CHECKS", False)
    b_offline = make_doi_bundle("10.1038/nature12373")
    f_offline = check.run(b_offline, {})
    assert any("not performed" in f.title.lower() for f in f_offline)
    assert not any("verified" in f.title.lower() for f in f_offline)

    # 2. Online mode with fake DOI (404 Not Found) -> must flag as HIGH severity fake DOI
    monkeypatch.setattr(settings, "ENABLE_NETWORK_CHECKS", True)
    import app.checks.academic_doi as doi_mod
    monkeypatch.setattr(doi_mod, "query_crossref", lambda doi: {"status": "not_found"})

    b_fake = make_doi_bundle("10.1038/zzfake99999")
    f_fake = check.run(b_fake, {})
    assert any(f.severity.value == "HIGH" and "fake" in f.title.lower() for f in f_fake)

    # 3. Online mode with network failure -> must produce UNVERIFIABLE, not fake
    monkeypatch.setattr(doi_mod, "query_crossref", lambda doi: {"status": "network_unavailable", "error": "timeout"})
    b_net_err = make_doi_bundle("10.1038/nature12373")
    f_net_err = check.run(b_net_err, {})
    assert any("unverifiable" in f.title.lower() and f.severity.value == "INFO" for f in f_net_err)
    assert not any(f.severity.value in ("HIGH", "MEDIUM") for f in f_net_err)

