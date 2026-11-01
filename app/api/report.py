"""Report verification API endpoints (C4)."""
from fastapi import APIRouter

from app.core.signing import signer
from app.models.schemas import ReportVerificationRequest, ReportVerificationResponse

router = APIRouter(prefix="/v1/report", tags=["Report Verification"])


@router.post("/verify", response_model=ReportVerificationResponse)
async def verify_report_integrity(request: ReportVerificationRequest) -> ReportVerificationResponse:
    """Verify the authenticity and integrity of a verification report offline (C4)."""
    valid, reason = signer.verify_passport(request.report_json, request.passport)

    return ReportVerificationResponse(
        valid=valid,
        reason=reason,
        verified_document_sha256=request.passport.document_sha256 if valid else None,
        verified_report_sha256=request.passport.report_sha256 if valid else None,
        signed_at=request.passport.signed_at if valid else None,
    )
