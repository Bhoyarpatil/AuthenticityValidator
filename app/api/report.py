"""Report verification API endpoints (C4)."""
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from app.config import settings
from app.core.signing import signer
from app.models.schemas import EvidencePassport, ReportVerificationRequest, ReportVerificationResponse

router = APIRouter(prefix="/v1/report", tags=["Report Verification"])


def _trusted_public_keys() -> set[str]:
    """Public keys (hex) whose reports we accept: this instance's key plus PASSPORT_PUBLIC_KEY_PATH (hex file)."""
    keys = {signer.get_public_key_hex().lower()}
    if settings.PASSPORT_PUBLIC_KEY_PATH:
        path = Path(settings.PASSPORT_PUBLIC_KEY_PATH)
        if path.is_file():
            keys.update(token.strip().lower() for token in path.read_text(encoding="utf-8").split() if token.strip())
    return keys


def check_report(report_json: dict[str, Any], passport: EvidencePassport) -> tuple[bool, str, bool]:
    """Full offline validation. Returns (valid, reason, signed_by_this_instance)."""
    valid, reason = signer.verify_passport(report_json, passport)
    issued_here = passport.public_key_hex.lower() == signer.get_public_key_hex().lower()
    if valid:
        embedded_sha = (report_json.get("document_metadata") or {}).get("sha256")
        if embedded_sha != passport.document_sha256:
            return False, ("Passport document hash does not match the document hash recorded inside the report. "
                           "The report or passport has been altered."), issued_here
        if passport.public_key_hex.lower() not in _trusted_public_keys():
            return False, ("The signature is mathematically consistent but was made with an UNKNOWN key (not this "
                           "service's key and not in PASSPORT_PUBLIC_KEY_PATH). Anyone can create such a report, "
                           "so it is not accepted."), issued_here
    return valid, reason, issued_here


@router.post("/verify", response_model=ReportVerificationResponse)
async def verify_report_integrity(request: ReportVerificationRequest) -> ReportVerificationResponse:
    """Verify the authenticity and integrity of a verification report offline (C4)."""
    passport = request.passport
    valid, reason, issued_here = check_report(request.report_json, passport)
    return ReportVerificationResponse(
        valid=valid,
        reason=reason,
        verified_document_sha256=passport.document_sha256 if valid else None,
        verified_report_sha256=passport.report_sha256 if valid else None,
        signed_at=passport.signed_at if valid else None,
        issued_by_this_instance=issued_here if valid else None,
    )
