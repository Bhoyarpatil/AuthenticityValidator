"""Unit and integration tests for Phase 0: Scaffold, Security, Masking, Temp Storage, Signing."""
import io

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile

from app.config import settings
from app.core.masking import mask_data, mask_sensitive_text
from app.core.signing import signer
from app.core.temp_storage import ephemeral_temp_dir, sanitize_filename
from app.core.upload_validation import (
    read_and_validate_upload,
    validate_file_extension,
    validate_magic_bytes,
)
from app.main import app
from app.models.schemas import EvidencePassport


def test_config_offline_defaults():
    """Verify that default configuration is secure and offline-ready (R8)."""
    assert settings.ENABLE_NETWORK_CHECKS is False
    assert settings.ENABLE_DATA_MASKING is True
    assert settings.MAX_UPLOAD_BYTES > 0
    assert settings.MAX_PDF_PAGES == 50


def test_masking_patterns():
    """Verify privacy masking for 12-digit IDs, PANs, cards, and emails (R6)."""
    # 12-digit IDs
    sample_12 = "Citizen ID is 1234 5678 9012 in the file."
    masked_12 = mask_sensitive_text(sample_12)
    assert "1234 5678" not in masked_12
    assert "9012" in masked_12
    assert "XXXX-XXXX-9012" in masked_12

    # PAN
    sample_pan = "Tax identifier ABCDE1234F recorded."
    masked_pan = mask_sensitive_text(sample_pan)
    assert "ABCDE1234F" not in masked_pan
    assert "ABXXX1XXF" in masked_pan

    # Card
    sample_card = "Payment card: 4111 2222 3333 4444."
    masked_card = mask_sensitive_text(sample_card)
    assert "4111" not in masked_card
    assert "4444" in masked_card

    # Recursive structure masking
    data = {
        "user": "Alice",
        "doc_id": "1234-5678-9012",
        "nested": {"pan": "ABCDE1234F"}
    }
    masked_data = mask_data(data)
    assert "1234-5678-9012" not in masked_data["doc_id"]
    assert "ABCDE1234F" not in masked_data["nested"]["pan"]


def test_ephemeral_temp_storage():
    """Verify that temporary storage is strictly destroyed upon context exit (R6)."""
    temp_dir_path = None
    with ephemeral_temp_dir() as tmp_path:
        temp_dir_path = tmp_path
        assert tmp_path.exists()
        test_file = tmp_path / "sensitive.bin"
        test_file.write_bytes(b"sensitive content")
        assert test_file.exists()

    # After exit, directory and files MUST be gone
    assert not temp_dir_path.exists()


def test_sanitize_filename():
    """Verify filename sanitization prevents path traversal."""
    assert sanitize_filename("../../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\windows\\system32\\cmd.exe") == "cmd.exe"
    assert sanitize_filename("safe_document.pdf") == "safe_document.pdf"


def test_upload_extension_validation():
    """Verify supported and rejected extensions (R7)."""
    assert validate_file_extension("doc.pdf") == ".pdf"
    assert validate_file_extension("photo.PNG") == ".png"
    assert validate_file_extension("scan.JPEG") == ".jpeg"
    assert validate_file_extension("report.docx") == ".docx"

    with pytest.raises(HTTPException) as exc:
        validate_file_extension("malware.exe")
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        validate_file_extension("no_extension")
    assert exc.value.status_code == 400


def test_upload_magic_bytes_spoofing():
    """Verify that an executable disguised as a PDF is rejected (R7)."""
    # Spoofed PDF starting with DOS MZ header
    fake_pdf = b"MZ\x90\x00\x03\x00\x00\x00"
    with pytest.raises(HTTPException) as exc:
        validate_magic_bytes(".pdf", fake_pdf)
    assert exc.value.status_code == 400
    assert "Security violation" in exc.value.detail

    # Genuine PDF header
    valid_pdf = b"%PDF-1.7\r\n"
    validate_magic_bytes(".pdf", valid_pdf)  # Should not raise


@pytest.mark.asyncio
async def test_read_and_validate_upload_streaming_size_limit():
    """Verify streaming upload size limit enforcement (R7)."""
    content = b"%PDF-1.5 " + b"A" * 1000
    upload = UploadFile(filename="doc.pdf", file=io.BytesIO(content))

    # Should succeed with ample limit
    res_bytes, ext, mime = await read_and_validate_upload(upload, max_bytes=2000)
    assert ext == ".pdf"
    assert res_bytes == content

    # Should raise 413 when content exceeds limit
    upload_large = UploadFile(filename="doc.pdf", file=io.BytesIO(content))
    with pytest.raises(HTTPException) as exc:
        await read_and_validate_upload(upload_large, max_bytes=100)
    assert exc.value.status_code == 413


def test_evidence_passport_signing_and_verification():
    """Verify Ed25519 report signing and offline tampering detection (C4)."""
    doc_sha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    report = {
        "verification_id": "test-123",
        "risk_level": "LOW",
        "confidence": 0.95,
        "trust_level": "L2",
        "findings": [],
    }

    passport = signer.sign_report(doc_sha256, report)
    assert passport.document_sha256 == doc_sha256
    assert passport.signature_ed25519 is not None
    assert passport.public_key_hex is not None

    # Verify untampered report
    valid, msg = signer.verify_passport(report, passport)
    assert valid is True
    assert "successfully verified" in msg

    # Tamper with report content -> verification MUST fail
    tampered_report = dict(report)
    tampered_report["risk_level"] = "HIGH"
    valid, msg = signer.verify_passport(tampered_report, passport)
    assert valid is False
    assert "Report hash mismatch" in msg

    # Tamper with signature bytes -> verification MUST fail
    tampered_passport = EvidencePassport(
        passport_version=passport.passport_version,
        document_sha256=passport.document_sha256,
        report_sha256=passport.report_sha256,
        signature_ed25519="00" * 64,
        public_key_hex=passport.public_key_hex,
        signed_at=passport.signed_at,
        issuer=passport.issuer,
    )
    valid, msg = signer.verify_passport(report, tampered_passport)
    assert valid is False


def test_health_api():
    """Verify /v1/health endpoint functionality and security headers (R7)."""
    client = TestClient(app)
    response = client.get("/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["version"] == "1.0.0"
    assert data["offline_mode"] is True

    # Check security headers
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert "Content-Security-Policy" in response.headers
