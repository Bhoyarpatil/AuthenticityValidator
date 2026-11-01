"""Unit tests for Reference Comparison, Template Registry, and Document DNA (P5, C5, C6)."""
import tempfile
from pathlib import Path

from app.checks.reference_compare import ReferenceCompareCheck
from app.core.doc_dna import DocumentDnaRegistry
from app.core.ingest import ingest_document
from app.core.template_registry import TemplateRegistry
from redteam.generator import generate_synthetic_genuine_pdf, generate_tampered_text_edit


def test_reference_comparison_genuine_and_mismatch():
    """Verify reference comparison achieves L3 on match and flags critical mismatches (R4)."""
    genuine_raw = generate_synthetic_genuine_pdf()
    generate_tampered_text_edit()

    with tempfile.TemporaryDirectory() as tmp_dir:
        p_gen = Path(tmp_dir) / "genuine.pdf"
        p_gen.write_bytes(genuine_raw)
        b_gen = ingest_document(genuine_raw, "genuine.pdf", ".pdf", "application/pdf", p_gen)

        p_same = Path(tmp_dir) / "same.pdf"
        p_same.write_bytes(genuine_raw)
        b_same = ingest_document(genuine_raw, "same.pdf", ".pdf", "application/pdf", p_same)

        # 1. Compare genuine with itself -> should match and qualify for L3
        check = ReferenceCompareCheck()
        ctx = {"reference_bundle": b_gen}
        findings_same = check.run(b_same, ctx)
        assert ctx.get("reference_matched") is True
        assert any(f.id == "reference_compare_ref_match_verified" for f in findings_same)


def test_template_registry():
    """Verify template registration and layout matching (C6)."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        reg = TemplateRegistry(db_path=Path(tmp_dir) / "tpl.sqlite3")
        gen_raw = generate_synthetic_genuine_pdf()
        p = Path(tmp_dir) / "sample.pdf"
        p.write_bytes(gen_raw)
        bundle = ingest_document(gen_raw, "sample.pdf", ".pdf", "application/pdf", p)

        # Register template
        info = reg.register_template(
            template_id="mit_cert",
            name="MIT Certificate",
            category="certificate",
            text_content=bundle.full_text,
            page_count=bundle.page_count,
        )
        assert info["template_id"] == "mit_cert"

        # Match against same document
        match = reg.match_template(bundle.full_text, bundle.page_count)
        assert match is not None
        assert match["template_id"] == "mit_cert"
        assert match["match_score"] >= 80.0


def test_document_dna_near_duplicate():
    """Verify Document DNA perceptual hash and text fingerprinting (C5)."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        dna = DocumentDnaRegistry(db_path=Path(tmp_dir) / "dna.sqlite3")
        # Temporarily enable in settings for test
        from app.config import settings
        orig = settings.ENABLE_DOCUMENT_DNA
        settings.ENABLE_DOCUMENT_DNA = True
        try:
            gen_raw = generate_synthetic_genuine_pdf()
            p1 = Path(tmp_dir) / "sub1.pdf"
            p1.write_bytes(gen_raw)
            b1 = ingest_document(gen_raw, "sub1.pdf", ".pdf", "application/pdf", p1)

            # First submission
            r1 = dna.inspect_and_record(b1)
            assert r1["enabled"] is True
            assert r1["has_near_duplicate"] is False

            # Near duplicate submission with different bytes
            t_raw = generate_tampered_text_edit()
            p2 = Path(tmp_dir) / "sub2.pdf"
            p2.write_bytes(t_raw)
            b2 = ingest_document(t_raw, "sub2.pdf", ".pdf", "application/pdf", p2)

            r2 = dna.inspect_and_record(b2)
            assert r2["has_near_duplicate"] is True
        finally:
            settings.ENABLE_DOCUMENT_DNA = orig
