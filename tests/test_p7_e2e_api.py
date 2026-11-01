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
    assert data["confidence"] >= 0.85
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
    """Verify endpoint processes Word document with LOW risk."""
    docx_bytes = generate_synthetic_genuine_docx()
    files = {
        "file": (
            "letter.docx",
            io.BytesIO(docx_bytes),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    }
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 200
    data = resp.json()
    assert data["risk_level"] == "LOW"


def test_api_verify_unknown_type_rejected():
    """Verify endpoint rejects unknown file extensions (R7)."""
    files = {"file": ("malicious.xyz", io.BytesIO(b"random bytes"), "application/octet-stream")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 400
    assert "Unsupported file extension" in resp.json()["detail"]


def test_api_verify_spoofed_exe_rejected():
    """Verify endpoint rejects executable disguised as PDF (R7)."""
    spoofed_bytes = b"MZ\x90\x00\x03\x00\x00\x00" + b"A" * 100
    files = {"file": ("spoofed.pdf", io.BytesIO(spoofed_bytes), "application/pdf")}
    resp = client.post("/v1/verify", files=files)
    assert resp.status_code == 400
    assert "Security violation" in resp.json()["detail"]


def test_api_verify_output_pdf_format():
    """Verify endpoint returns binary PDF report when requested."""
    pdf_bytes = generate_synthetic_genuine_pdf()
    files = {"file": ("certificate.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    data = {"output_format": "pdf"}
    resp = client.post("/v1/verify", files=files, data=data)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF-")


def test_api_report_offline_verification():
    """Verify Evidence Passport offline verification endpoint (C4)."""
    # 1. Get verified report
    pdf_bytes = generate_synthetic_genuine_pdf()
    files = {"file": ("certificate.pdf", io.BytesIO(pdf_bytes), "application/pdf")}
    resp = client.post("/v1/verify", files=files)
    report_data = resp.json()

    # 2. Verify untampered report
    verify_payload = {
        "report_json": report_data,
        "passport": report_data["passport"],
    }
    v_resp = client.post("/v1/report/verify", json=verify_payload)
    assert v_resp.status_code == 200
    v_data = v_resp.json()
    assert v_data["valid"] is True

    # 3. Verify tampered report is rejected
    tampered_report = dict(report_data)
    tampered_report["risk_level"] = "HIGH"
    bad_payload = {
        "report_json": tampered_report,
        "passport": report_data["passport"],
    }
    bad_resp = client.post("/v1/report/verify", json=bad_payload)
    assert bad_resp.status_code == 200
    assert bad_resp.json()["valid"] is False
