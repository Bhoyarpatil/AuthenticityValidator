"""End-to-end integration tests through the real FastAPI HTTP interface (P10)."""
import io

from fastapi.testclient import TestClient

from app.main import app
from redteam.generator import (
    generate_synthetic_genuine_docx,
    generate_synthetic_genuine_image,
    generate_synthetic_genuine_pdf,
    generate_tampered_text_edit,
)

client = TestClient(app)


def test_api_verify_genuine_pdf():
    """Verify endpoint processes genuine PDF with LOW risk."""
    pdf_bytes = generate_synthetic_genuine_pdf()
    files = {"file": ("certificate.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["risk_level"] == "LOW"
    assert data["trust_level"] == "L1"
    assert data["confidence"] > 0.40
    assert "passport" in data
    assert data["passport"]["signature_ed25519"] is not None


def test_api_verify_tampered_pdf():
    """Verify endpoint detects tampered PDF with HIGH risk."""
    tampered_bytes = generate_tampered_text_edit()
    files = {"file": ("tampered.pdf", io.BytesIO(tampered_bytes), "application/pdf")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["risk_level"] == "HIGH"
    assert any(f["severity"] == "HIGH" for f in data["findings"])


def test_api_verify_genuine_image():
    """Verify endpoint processes image with LOW risk."""
    img_bytes = generate_synthetic_genuine_image()
    files = {"file": ("invoice.png", io.BytesIO(img_bytes), "image/png")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["risk_level"] == "LOW"


def test_api_verify_genuine_docx():
    """Verify endpoint processes DOCX with LOW risk."""
    docx_bytes = generate_synthetic_genuine_docx()
    files = {"file": ("letter.docx", io.BytesIO(docx_bytes), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["risk_level"] == "LOW"


def test_api_reject_unknown_extension():
    """Verify upload validation rejects unsupported extension."""
    files = {"file": ("test.xyz", io.BytesIO(b"fake data"), "application/octet-stream")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 400
    assert "Unsupported file extension" in resp.json()["detail"]


def test_api_reject_spoofed_executable():
    """Verify upload validation rejects spoofed executable."""
    fake_exe = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 100
    files = {"file": ("payload.pdf", io.BytesIO(fake_exe), "application/pdf")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 400
    assert "Security violation" in resp.json()["detail"]


def test_api_verify_pdf_report_output():
    """Verify endpoint returns binary PDF when output_format=pdf."""
    pdf_bytes = generate_synthetic_genuine_pdf()
    files = {"file": ("certificate.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    resp = client.post("/v1/verify", files=files, data={"output_format": "pdf"})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF-")


def test_api_report_offline_verification():
    """Verify offline report verification endpoint using Evidence Passport."""
    pdf_bytes = generate_synthetic_genuine_pdf()
    files = {"file": ("certificate.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 200
    report_data = resp.json()
    passport = report_data["passport"]

    verify_payload = {
        "report_json": report_data,
        "passport": passport,
    }
    v_resp = client.post("/v1/report/verify", json=verify_payload)
    assert v_resp.status_code == 200
    v_data = v_resp.json()
    assert v_data["valid"] is True
    assert v_data["verified_document_sha256"] == passport["document_sha256"]

    # Tamper with report
    tampered_report = dict(report_data)
    tampered_report["confidence"] = 0.12
    v_resp_tampered = client.post(
        "/v1/report/verify",
        json={"report_json": tampered_report, "passport": passport}
    )
    assert v_resp_tampered.status_code == 200
    assert v_resp_tampered.json()["valid"] is False
    assert "mismatch" in v_resp_tampered.json()["reason"].lower()
