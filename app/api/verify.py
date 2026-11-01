"""Verification API endpoints (P0, P1, P6, P7)."""

from fastapi import APIRouter, File, Form, Response, UploadFile
from fastapi.responses import JSONResponse

from app.checks.registry import registry
from app.core.ingest import ingest_document
from app.core.logging import logger
from app.core.temp_storage import ephemeral_temp_dir, sanitize_filename
from app.core.upload_validation import read_and_validate_upload
from app.models.page import DocumentBundle
from app.models.schemas import Finding, VerificationResult
from app.report.json_report import generate_json_report
from app.report.pdf_report import generate_pdf_report
from app.scoring.boosters import generate_confidence_boosters
from app.scoring.fusion import compute_evidence_fusion

router = APIRouter(prefix="/v1", tags=["Verification"])


def verify_bundle(
    bundle: DocumentBundle,
    reference_bundle: DocumentBundle | None = None,
) -> VerificationResult:
    """Core verification pipeline executing all applicable checks, fusion, and reporting."""
    context = {
        "reference_bundle": reference_bundle,
        "has_substantial_text": len(bundle.full_text.strip()) > 30,
        "has_valid_digital_signature": False,
        "has_verifiable_qr": False,
        "reference_matched": False,
        "template_matched": False,
        "issuer_confirmed": False,
    }

    # Discover and execute checks for this file extension
    checks = registry.get_checks_for_extension(bundle.extension)
    all_findings: list[Finding] = []

    for check in checks:
        try:
            findings = check.run(bundle, context)
            all_findings.extend(findings)
        except Exception as exc:
            logger.error(f"Error running check {check.id}: {exc}")
            all_findings.append(
                check.create_finding(
                    "check_error",
                    f"{check.name} Execution Error",
                    "INFO",
                    f"Check encountered an unexpected error: {exc}",
                )
            )

    # Scoring Fusion
    (
        risk_level,
        confidence,
        trust_level,
        highest_reason,
        why_not_higher,
        explanation,
    ) = compute_evidence_fusion(all_findings, context)

    # Confidence Boosters
    boosters = generate_confidence_boosters(trust_level, all_findings, context)

    # Generate JSON Report with Masking and Evidence Passport
    return generate_json_report(
        bundle=bundle,
        risk_level=risk_level,
        confidence=confidence,
        trust_level=trust_level,
        highest_reason=highest_reason,
        why_not_higher=why_not_higher,
        findings=all_findings,
        boosters=boosters,
        explanation=explanation,
    )


@router.post("/verify")
async def verify_document(
    file: UploadFile = File(...),
    reference_file: UploadFile | None = File(None),
    output_format: str = Form("json"),  # 'json' or 'pdf'
) -> Response:
    """Verify any supported document (PDF, PNG, JPG/JPEG, DOCX) (R1, R2)."""
    # Create ephemeral workspace guaranteed to be purged on completion (R6)
    with ephemeral_temp_dir() as temp_dir:
        # Read and validate primary document upload
        raw_bytes, ext, mime = await read_and_validate_upload(file)
        safe_name = sanitize_filename(file.filename or f"doc{ext}")
        temp_file_path = temp_dir / safe_name
        temp_file_path.write_bytes(raw_bytes)

        bundle = ingest_document(
            raw_bytes=raw_bytes,
            filename=safe_name,
            extension=ext,
            mime_type=mime,
            temp_path=temp_file_path,
        )

        # Ingest optional reference document
        ref_bundle = None
        if reference_file and reference_file.filename:
            ref_bytes, ref_ext, ref_mime = await read_and_validate_upload(reference_file)
            ref_name = sanitize_filename(reference_file.filename)
            ref_path = temp_dir / f"ref_{ref_name}"
            ref_path.write_bytes(ref_bytes)
            ref_bundle = ingest_document(
                raw_bytes=ref_bytes,
                filename=ref_name,
                extension=ref_ext,
                mime_type=ref_mime,
                temp_path=ref_path,
            )

        # Execute verification
        result = verify_bundle(bundle, ref_bundle)

        if output_format.lower() == "pdf":
            pdf_bytes = generate_pdf_report(result)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f"attachment; filename=Verification_Report_{result.verification_id}.pdf"
                },
            )

        return JSONResponse(content=result.model_dump(mode="json"))
