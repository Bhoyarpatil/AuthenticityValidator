"""Comprehensive test harness fulfilling all Requirements (Phase 1)."""
import io
import os
import shutil
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.ingest import ingest_document
from app.core.signing import signer
from app.core.enrichment import enrich_bundle
from tests.generate_fixtures import (
    FIXTURES_DIR,
    write_all_fixtures,
    create_genuine_certificate_pdf,
    create_genuine_marksheet_image,
    create_genuine_docx,
    create_hindi_certificate_image,
    create_marathi_marksheet_image,
    create_fee_receipt_pdf,
    create_same_type_matching_reference_pdf,
    create_same_type_differing_fields_reference_pdf,
    create_tampered_number_image,
    create_tampered_font_name_image,
    create_tampered_copypaste_image,
    create_tampered_pdf_text_layer,
    create_tampered_dates_pdf,
)

client = TestClient(app)

@pytest.fixture(scope="session", autouse=True)
def setup_fixtures():
    """Ensure all synthetic fixtures exist before tests run."""
    write_all_fixtures()


# ==============================================================================
# A. Backend API Tests
# ==============================================================================

def test_health_endpoint():
    """GET /v1/health returns 200, reports tesseract_available true with eng, hin, mar, osd."""
    resp = client.get("/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["tesseract_available"] is True
    langs = data["tesseract_languages"]
    for expected in ["eng", "hin", "mar", "osd"]:
        assert expected in langs, f"Expected {expected} in tesseract languages: {langs}"


def test_secrets_and_security_headers():
    """GET /.env and GET /local_signing_key.pem return 404. Security headers are present."""
    # Test hidden files
    for secret in ["/.env", "/local_signing_key.pem", "/.git/config"]:
        resp = client.get(secret)
        assert resp.status_code == 404, f"Secret {secret} should return 404, got {resp.status_code}"

    # Test security headers on health
    resp = client.get("/v1/health")
    assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert resp.headers.get("X-Frame-Options") == "DENY"
    assert resp.headers.get("X-XSS-Protection") == "1; mode=block"
    assert "Content-Security-Policy" in resp.headers


def test_upload_rejections():
    """Upload rejections: txt renamed to .pdf, 0-byte, corrupt PDF, >20MB, unsupported ext, mismatched content.
    Each must return clear 4xx error and never crash (no 500).
    """
    # 1. .txt renamed to .pdf
    resp = client.post("/v1/verify", files={"file": ("fake.pdf", io.BytesIO(b"Hello plain text"), "application/pdf")})
    assert resp.status_code == 400
    assert "header bytes do not match" in resp.json()["detail"]

    # 2. 0-byte file
    resp = client.post("/v1/verify", files={"file": ("empty.pdf", io.BytesIO(b""), "application/pdf")})
    assert resp.status_code == 400
    assert "empty" in resp.json()["detail"].lower()

    # 3. Corrupted PDF
    corrupt_pdf = b"%PDF-1.4\n%corrupted data without proper xref or trailer\n%%EOF"
    resp = client.post("/v1/verify", files={"file": ("corrupt.pdf", io.BytesIO(corrupt_pdf), "application/pdf")})
    assert resp.status_code == 400
    assert "Failed to parse PDF" in resp.json()["detail"]

    # 4. File over 20MB
    large_payload = b"%PDF-1.4\n" + (b"0" * (20 * 1024 * 1024 + 1024))
    resp = client.post("/v1/verify", files={"file": ("huge.pdf", io.BytesIO(large_payload), "application/pdf")})
    assert resp.status_code == 413
    assert "maximum allowable limit" in resp.json()["detail"]

    # 5. Unsupported extension (.xyz)
    resp = client.post("/v1/verify", files={"file": ("unknown.xyz", io.BytesIO(b"some data"), "application/octet-stream")})
    assert resp.status_code == 400
    assert "Unsupported file extension" in resp.json()["detail"]

    # 6. Mismatched extension (.png extension with GIF header)
    resp = client.post("/v1/verify", files={"file": ("mismatch.png", io.BytesIO(b"GIF89a\x01\x00"), "image/png")})
    assert resp.status_code == 400
    assert "header bytes do not match" in resp.json()["detail"]


def test_genuine_documents():
    """Genuine-document tests: synthetic certificate PDF, synthetic marksheet image, a DOCX.
    Each returns 200 with a valid report.
    """
    # 1. Certificate PDF
    cert_bytes = create_genuine_certificate_pdf()
    resp = client.post("/v1/verify", files={"file": ("certificate.pdf", io.BytesIO(cert_bytes), "application/pdf")})
    assert resp.status_code == 200
    res = resp.json()
    assert res["risk_level"] == "LOW"
    assert res["trust_level"] == "L1"

    # 2. Marksheet Image
    marksheet_bytes = create_genuine_marksheet_image()
    resp = client.post("/v1/verify", files={"file": ("marksheet.png", io.BytesIO(marksheet_bytes), "image/png")})
    assert resp.status_code == 200
    res = resp.json()
    assert res["risk_level"] == "LOW"
    assert res["trust_level"] == "L1"

    # 3. DOCX
    docx_bytes = create_genuine_docx()
    resp = client.post("/v1/verify", files={"file": ("letter.docx", io.BytesIO(docx_bytes), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert resp.status_code == 200
    res = resp.json()
    assert res["risk_level"] == "LOW"
    assert res["trust_level"] == "L1"


def test_multilingual_ocr():
    """Multilingual OCR: synthetic images with Hindi and Marathi text.
    Assert the extracted text contains expected words. If OCR quality is poor, report it.
    """
    # 1. Hindi Certificate
    hindi_bytes = create_hindi_certificate_image()
    b_hin = ingest_document(hindi_bytes, "hindi.png", ".png", "image/png")
    enrich_bundle(b_hin)
    hin_text = b_hin.full_text
    assert len(hin_text.strip()) > 20
    # Assert expected Hindi words extracted
    assert any(w in hin_text for w in ["माध्यमिक", "शिक्षा", "बोर्ड", "प्रमाण", "राहुल", "नाम"])

    # 2. Marathi Marksheet
    marathi_bytes = create_marathi_marksheet_image()
    b_mar = ingest_document(marathi_bytes, "marathi.png", ".png", "image/png")
    enrich_bundle(b_mar)
    mar_text = b_mar.full_text
    assert len(mar_text.strip()) > 20
    # Assert expected Marathi words extracted
    assert any(w in mar_text for w in ["महाराष्ट्र", "शिक्षण", "मंडळ", "गुणपत्रक", "नाव", "दिनांक"])


def test_tamper_detection():
    """Critical TAMPER tests: prove that edits change the result or produce clearly relevant findings.
    (1) one number or mark changed in image
    (2) a name replaced with different font/size
    (3) region copy-pasted over another
    (4) PDF text layer edited
    (5) document with impossible dates
    """
    # (1) Number changed in image -> corrupts checksum
    num_bytes = create_tampered_number_image()
    resp = client.post("/v1/verify", files={"file": ("tampered_number.png", io.BytesIO(num_bytes), "image/png")})
    assert resp.status_code == 200
    res = resp.json()
    assert res["risk_level"] in ("HIGH", "MEDIUM")
    assert any("checksum" in f["title"].lower() or "verhoeff" in f["title"].lower() for f in res["findings"])

    # (2) Name replaced with different font and size -> text style consistency
    font_bytes = create_tampered_font_name_image()
    resp = client.post("/v1/verify", files={"file": ("tampered_font.png", io.BytesIO(font_bytes), "image/png")})
    assert resp.status_code == 200
    res = resp.json()
    assert any("style" in f["id"] or "noise" in f["id"] or f["severity"] == "MEDIUM" for f in res["findings"])

    # (3) Region copy-pasted over another (copy-move)
    cp_bytes = create_tampered_copypaste_image()
    resp = client.post("/v1/verify", files={"file": ("tampered_copypaste.png", io.BytesIO(cp_bytes), "image/png")})
    assert resp.status_code == 200
    res = resp.json()
    assert any("copymove" in f["id"] or "noise" in f["id"] or f["severity"] == "MEDIUM" for f in res["findings"])

    # (4) PDF text layer edited (corrupted ID) -> HIGH risk
    tl_bytes = create_tampered_pdf_text_layer()
    resp = client.post("/v1/verify", files={"file": ("tampered_tl.pdf", io.BytesIO(tl_bytes), "application/pdf")})
    assert resp.status_code == 200
    res = resp.json()
    assert res["risk_level"] == "HIGH"
    assert any(f["severity"] == "HIGH" for f in res["findings"])

    # (5) Impossible dates (Issue date before Date of Birth) -> HIGH risk
    dt_bytes = create_tampered_dates_pdf()
    resp = client.post("/v1/verify", files={"file": ("tampered_dates.pdf", io.BytesIO(dt_bytes), "application/pdf")})
    assert resp.status_code == 200
    res = resp.json()
    assert res["risk_level"] == "HIGH"
    assert any("chronological" in f["title"].lower() or "issue_before_dob" in f["id"] or "expiry_before_issue" in f["id"] for f in res["findings"])


def test_reference_scenarios():
    """Reference tests:
    (1) same-type genuine reference with matching fields -> L3
    (2) same-type reference with different name/ID/marks -> differences flagged
    (3) different document type as reference (marksheet vs fee receipt) -> type mismatch
    (4) identical file as its own reference -> identical_file, not L3
    (5) no reference -> not performed
    """
    cert_bytes = create_genuine_certificate_pdf()

    # (1) Matching reference -> L3
    ref_matching = create_same_type_matching_reference_pdf()
    resp = client.post(
        "/v1/verify",
        files={
            "file": ("cert.pdf", io.BytesIO(cert_bytes), "application/pdf"),
            "reference_file": ("ref.pdf", io.BytesIO(ref_matching), "application/pdf"),
        }
    )
    assert resp.status_code == 200
    res = resp.json()
    assert res["trust_level"] == "L3"
    assert res["reference_comparison"]["status"] == "compared_match"
    assert res["reference_comparison"]["independent_reference"] is True

    # (2) Same type differing fields
    ref_diff = create_same_type_differing_fields_reference_pdf()
    resp = client.post(
        "/v1/verify",
        files={
            "file": ("cert.pdf", io.BytesIO(cert_bytes), "application/pdf"),
            "reference_file": ("ref_diff.pdf", io.BytesIO(ref_diff), "application/pdf"),
        }
    )
    assert resp.status_code == 200
    res = resp.json()
    assert res["trust_level"] != "L3"
    assert res["reference_comparison"]["status"] == "compared_differences"
    assert any("ref_field_mismatch" in f["id"] or "mismatch" in f["title"].lower() for f in res["findings"])

    # (3) Different document type (marksheet image vs fee receipt PDF)
    marksheet_bytes = create_genuine_marksheet_image()
    fee_bytes = create_fee_receipt_pdf()
    resp = client.post(
        "/v1/verify",
        files={
            "file": ("marksheet.png", io.BytesIO(marksheet_bytes), "image/png"),
            "reference_file": ("fee.pdf", io.BytesIO(fee_bytes), "application/pdf"),
        }
    )
    assert resp.status_code == 200
    res = resp.json()
    assert res["reference_comparison"]["status"] == "type_mismatch"
    assert any("ref_type_mismatch" in f["id"] for f in res["findings"])
    assert res["trust_level"] != "L3"

    # (4) Identical file as its own reference
    resp = client.post(
        "/v1/verify",
        files={
            "file": ("cert.pdf", io.BytesIO(cert_bytes), "application/pdf"),
            "reference_file": ("same.pdf", io.BytesIO(cert_bytes), "application/pdf"),
        }
    )
    assert resp.status_code == 200
    res = resp.json()
    assert res["trust_level"] != "L3"
    assert res["reference_comparison"]["status"] == "identical_file"
    assert res["reference_comparison"]["independent_reference"] is False
    assert any("identical_reference" in f["id"] for f in res["findings"])

    # (5) No reference
    resp = client.post(
        "/v1/verify",
        files={"file": ("cert.pdf", io.BytesIO(cert_bytes), "application/pdf")}
    )
    assert resp.status_code == 200
    res = resp.json()
    assert res["reference_comparison"]["status"] == "not_supplied"
    assert res["reference_comparison"]["performed"] is False


def test_wording_and_qualifications():
    """Wording tests: at L0/L1 the assessment text must NOT contain ungrounded claims like 'passed all authenticity'
    without the 'not verified against the issuer' qualification. Never imply genuine without L2+.
    """
    cert_bytes = create_genuine_certificate_pdf()
    resp = client.post("/v1/verify", files={"file": ("cert.pdf", io.BytesIO(cert_bytes), "application/pdf")})
    res = resp.json()
    assert res["trust_level"] in ("L0", "L1")
    explanation = res["explanation"]
    assert "not been verified against the issuer" in explanation.lower() or "not verified" in explanation.lower()
    assert "passed all authenticity" not in explanation.lower()


def test_score_breakdown():
    """Score tests: breakdown is present, points sum to the displayed confidence total,
    and confidence changes when evidence changes.
    """
    cert_bytes = create_genuine_certificate_pdf()
    resp = client.post("/v1/verify", files={"file": ("cert.pdf", io.BytesIO(cert_bytes), "application/pdf")})
    res = resp.json()
    breakdown = res.get("score_breakdown")
    assert breakdown is not None
    components = breakdown["components"]
    assert len(components) > 0
    sum_pts = sum(c["points"] for c in components)
    assert sum_pts == breakdown["total_points"]
    assert round(breakdown["total_points"] / 100.0, 2) == round(res["confidence"], 2)


def test_evidence_passport_integrity():
    """Evidence Passport:
    - sign a report and verify it (must pass)
    - modify one char of report JSON (must fail)
    - modify signature (must fail)
    - confirm document SHA-256 matches uploaded file
    """
    cert_bytes = create_genuine_certificate_pdf()
    resp = client.post("/v1/verify", files={"file": ("cert.pdf", io.BytesIO(cert_bytes), "application/pdf")})
    report = resp.json()
    passport = report["passport"]
    assert passport is not None

    # Compute actual SHA-256 of cert_bytes
    import hashlib
    actual_sha = hashlib.sha256(cert_bytes).hexdigest()
    assert passport["document_sha256"] == actual_sha

    # 1. Normal verification -> pass
    v_resp = client.post("/v1/report/verify", json={"report_json": report, "passport": passport})
    assert v_resp.status_code == 200
    assert v_resp.json()["valid"] is True
    assert v_resp.json()["issued_by_this_instance"] is True

    # 2. Modify one char in report JSON -> fail
    altered_report = dict(report)
    altered_report["explanation"] = altered_report["explanation"] + "!"
    v_resp_alt = client.post("/v1/report/verify", json={"report_json": altered_report, "passport": passport})
    assert v_resp_alt.status_code == 200
    assert v_resp_alt.json()["valid"] is False
    assert "mismatch" in v_resp_alt.json()["reason"].lower()

    # 3. Modify signature -> fail
    altered_passport = dict(passport)
    sig = altered_passport["signature_ed25519"]
    # Change first hex char of signature
    new_char = 'a' if sig[0] != 'a' else 'b'
    altered_passport["signature_ed25519"] = new_char + sig[1:]
    v_resp_sig = client.post("/v1/report/verify", json={"report_json": report, "passport": altered_passport})
    assert v_resp_sig.status_code == 200
    assert v_resp_sig.json()["valid"] is False


def test_pdf_report_endpoint():
    """PDF report download works, opens with valid PDF header, and renders existing report."""
    cert_bytes = create_genuine_certificate_pdf()
    resp = client.post("/v1/verify", files={"file": ("cert.pdf", io.BytesIO(cert_bytes), "application/pdf")})
    report = resp.json()

    # Call /v1/report/pdf
    pdf_resp = client.post("/v1/report/pdf", json=report)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")


def test_concurrency_and_zero_persistence():
    """Concurrency and robustness: 5 uploads simultaneously without error or state leaks.
    Confirm zero data persistence on disk.
    """
    cert_bytes = create_genuine_certificate_pdf()

    def do_upload(i):
        files = {"file": (f"cert_{i}.pdf", io.BytesIO(cert_bytes), "application/pdf")}
        r = client.post("/v1/verify", files=files)
        return r.status_code

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [executor.submit(do_upload, i) for i in range(5)]
        results = [f.result() for f in futures]

    assert all(code == 200 for code in results)

    # Check for temporary upload files on disk
    # No .pdf or .png files with upload prefixes should exist in repo
    root = Path(__file__).parent.parent
    stray_files = list(root.glob("av_req_*")) + list(root.glob("temp_uploads/*"))
    assert len(stray_files) == 0

