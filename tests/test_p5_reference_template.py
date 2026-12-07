"""Unit tests for Reference Comparison, Template Registry, and Document DNA (P5, C5, C6)."""
import tempfile
from pathlib import Path

from app.checks.reference_compare import ReferenceCompareCheck
from app.core.doc_dna import DocumentDnaRegistry
from app.core.ingest import ingest_document
from app.core.template_registry import TemplateRegistry
from tests.generate_fixtures import (
    create_genuine_certificate_pdf,
    create_same_type_matching_reference_pdf,
    create_same_type_differing_fields_reference_pdf,
    create_fee_receipt_pdf,
)


def test_reference_comparison_different_type():
    """Verify different document types (e.g. certificate vs fee receipt) flag a type mismatch."""
    cert_raw = create_genuine_certificate_pdf()
    receipt_raw = create_fee_receipt_pdf()

    b_cert = ingest_document(cert_raw, "cert.pdf", ".pdf", "application/pdf")
    b_receipt = ingest_document(receipt_raw, "receipt.pdf", ".pdf", "application/pdf")

    check = ReferenceCompareCheck()
    ctx = {"reference_bundle": b_receipt}
    findings = check.run(b_cert, ctx)
    assert any(f.id == "reference_compare_ref_type_mismatch" for f in findings)
    assert ctx.get("reference_comparison").status == "type_mismatch"
    assert ctx.get("reference_matched") is not True


def test_reference_comparison_same_type_matching():
    """Verify same-type matching reference achieves L3 match."""
    cert_raw = create_genuine_certificate_pdf()
    ref_raw = create_same_type_matching_reference_pdf()

    b_cert = ingest_document(cert_raw, "cert.pdf", ".pdf", "application/pdf")
    b_ref = ingest_document(ref_raw, "ref.pdf", ".pdf", "application/pdf")

    check = ReferenceCompareCheck()
    ctx = {"reference_bundle": b_ref}
    findings = check.run(b_cert, ctx)
    assert ctx.get("reference_matched") is True
    assert any(f.id == "reference_compare_ref_match_verified" for f in findings)
    assert ctx.get("reference_comparison").status == "compared_match"


def test_reference_comparison_same_type_differing_fields():
    """Verify same-type reference with differing fields flags differences."""
    cert_raw = create_genuine_certificate_pdf()
    ref_diff_raw = create_same_type_differing_fields_reference_pdf()

    b_cert = ingest_document(cert_raw, "cert.pdf", ".pdf", "application/pdf")
    b_ref_diff = ingest_document(ref_diff_raw, "ref_diff.pdf", ".pdf", "application/pdf")

    check = ReferenceCompareCheck()
    ctx = {"reference_bundle": b_ref_diff}
    findings = check.run(b_cert, ctx)
    assert ctx.get("reference_matched") is not True
    assert ctx.get("reference_comparison").status == "compared_differences"
    assert any(f.id == "reference_compare_ref_field_mismatch" for f in findings)


def test_reference_comparison_identical_file():
    """Verify uploading identical file as reference flags identical_file and does not grant L3."""
    cert_raw = create_genuine_certificate_pdf()
    b_cert = ingest_document(cert_raw, "cert.pdf", ".pdf", "application/pdf")
    b_same = ingest_document(cert_raw, "same.pdf", ".pdf", "application/pdf")

    check = ReferenceCompareCheck()
    ctx = {"reference_bundle": b_same}
    findings = check.run(b_cert, ctx)
    assert ctx.get("reference_matched") is not True
    assert any(f.id == "reference_compare_identical_reference" for f in findings)
    assert ctx.get("reference_comparison").status == "identical_file"
    assert ctx.get("reference_comparison").independent_reference is False


def test_template_registry():
    """Verify template registration and layout matching (C6)."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        reg = TemplateRegistry(db_path=Path(tmp_dir) / "tpl.sqlite3")
        gen_raw = create_genuine_certificate_pdf()
        bundle = ingest_document(gen_raw, "sample.pdf", ".pdf", "application/pdf")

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


def test_forged_document_with_matching_forged_reference():
    """Verify that a forged document paired with a matching forged reference gets capped trust."""
    import io
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    from app.checks.reference_compare import ReferenceCompareCheck
    from app.core.ingest import ingest_document
    from app.scoring.fusion import compute_evidence_fusion
    from tests.generate_fixtures import get_invalid_synthetic_id

    def make_forged_cert(specimen: bool = False) -> bytes:
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=letter, pageCompression=0)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(100, 720, "METROPOLIS INSTITUTE OF TECHNOLOGY")
        c.setFont("Helvetica", 14)
        c.drawString(160, 680, "CERTIFICATE OF ACHIEVEMENT")
        c.setFont("Helvetica", 11)
        c.drawString(100, 620, "This is to certify that synthetic student Jane Doe")
        c.drawString(100, 560, f"Registration ID: {get_invalid_synthetic_id()}")
        c.drawString(100, 530, "Issue Date: 15/06/2023")
        c.drawString(100, 500, "Expiry Date: 15/06/2028")
        if specimen:
            c.setTitle("Specimen Reference")
            c.drawString(100, 60, "Specimen copy issued for comparison.")
        c.save()
        return buf.getvalue()

    doc_bytes = make_forged_cert(specimen=False)
    ref_bytes = make_forged_cert(specimen=True)

    b_doc = ingest_document(doc_bytes, "doc.pdf", ".pdf", "application/pdf")
    b_ref = ingest_document(ref_bytes, "ref.pdf", ".pdf", "application/pdf")

    check = ReferenceCompareCheck()
    ctx = {"reference_bundle": b_ref}
    findings = check.run(b_doc, ctx)

    # Reference check matches layout/structure
    assert ctx.get("reference_matched") is True
    assert ctx.get("user_reference_matched") is True

    # But fusion scores it with lower ceiling and explicit qualifier
    risk, conf, trust_level, highest_reason, _, explanation = compute_evidence_fusion(findings, ctx)
    assert trust_level.value == "L3"
    assert "reference not independently verified" in highest_reason
    assert "reference not independently verified" in explanation
    assert conf <= 0.75  # Capped below trusted template ceiling (92)

