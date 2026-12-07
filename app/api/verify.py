"""Verification API endpoints (P0, P1, P6, P7)."""
from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from app.api.report import check_report
from app.checks.registry import registry
from app.core.enrichment import enrich_bundle
from app.core.ingest import ingest_document
from app.core.logging import logger
from app.core.temp_storage import sanitize_filename
from app.core.upload_validation import read_and_validate_upload
from app.models.page import DocumentBundle
from app.models.schemas import Finding, VerificationResult
from app.report.json_report import generate_json_report
from app.report.pdf_report import generate_pdf_report
from app.scoring.boosters import generate_confidence_boosters
from app.scoring.fusion import compute_fusion_result

router = APIRouter(prefix="/v1", tags=["Verification"])


def verify_bundle(
    bundle: DocumentBundle,
    reference_bundle: DocumentBundle | None = None,
) -> VerificationResult:
    """Core verification pipeline: enrichment (OCR/fields/type), checks, fusion, reporting."""
    # Enrichment runs first and for BOTH documents so every check sees the same extracted text.
    enrich_bundle(bundle)
    if reference_bundle is not None:
        enrich_bundle(reference_bundle)

    ocr = bundle.metadata.get("ocr", {})
    conf = ocr.get("mean_confidence")
    exif_data = bundle.metadata.get("exif", {})
    context = {
        "reference_bundle": reference_bundle,
        "bundle_extension": bundle.extension,
        "has_exif": bool(exif_data),
        "has_substantial_text": len(bundle.full_text.strip()) > 30,
        "text_is_native": any(len(p.text.strip()) >= 20 for p in bundle.pages),
        "ocr_low_confidence": conf is not None and conf < 60.0,
        "has_valid_digital_signature": False,
        "qr_present": False,
        "reference_matched": False,
        "template_matched": False,
        "issuer_confirmed": False,
        "consistency_evaluated": [],
    }

    all_findings: list[Finding] = []
    for check in registry.get_checks_for_extension(bundle.extension):
        try:
            all_findings.extend(check.run(bundle, context))
        except Exception as exc:
            # Never log document content - only the check id and exception type.
            logger.error(f"Check {check.id} raised {type(exc).__name__}")
            all_findings.append(
                check.create_finding(
                    "check_error",
                    f"{check.name} Execution Error",
                    "INFO",
                    f"The check could not be completed ({type(exc).__name__}); its result is NOT included.",
                    metadata={"not_performed": True},
                )
            )

    fusion = compute_fusion_result(all_findings, context)
    boosters = generate_confidence_boosters(fusion.trust_level, all_findings, context)
    not_performed = sorted({f.title for f in all_findings if f.metadata.get("not_performed")})

    return generate_json_report(
        bundle=bundle,
        risk_level=fusion.risk_level,
        confidence=fusion.confidence,
        trust_level=fusion.trust_level,
        highest_reason=fusion.highest_reason,
        why_not_higher=fusion.why_not_higher,
        findings=all_findings,
        boosters=boosters,
        explanation=fusion.explanation,
        breakdown=fusion.breakdown,
        reference_comparison=context.get("reference_comparison"),
        not_performed=not_performed,
        analysis_limitation=fusion.analysis_limitation,
        limitation_reason=fusion.limitation_reason,
    )


async def _read_bundle(upload: UploadFile) -> DocumentBundle:
    """Validate, then ingest an upload entirely in memory (nothing is written to disk by the app)."""
    raw_bytes, ext, mime = await read_and_validate_upload(upload)
    safe_name = sanitize_filename(upload.filename or f"doc{ext}")
    return await run_in_threadpool(
        ingest_document, raw_bytes=raw_bytes, filename=safe_name, extension=ext, mime_type=mime
    )


@router.post("/verify")
async def verify_document(
    file: UploadFile = File(...),
    reference_file: UploadFile | None = File(None),
    output_format: str = Form("json"),  # 'json' or 'pdf'
) -> Response:
    """Verify any supported document (PDF, PNG, JPG/JPEG, DOCX) (R1, R2)."""
    bundle = await _read_bundle(file)
    ref_bundle = None
    if reference_file and reference_file.filename:
        ref_bundle = await _read_bundle(reference_file)

    # CPU-heavy work (OCR, rendering, forensics) must not block the event loop (concurrent requests, /health).
    result = await run_in_threadpool(verify_bundle, bundle, ref_bundle)

    if output_format.lower() == "pdf":
        pdf_bytes = await run_in_threadpool(generate_pdf_report, result)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=Verification_Report_{result.verification_id}.pdf"},
        )
    return JSONResponse(content=result.model_dump(mode="json"))


@router.post("/report/pdf")
async def render_report_pdf(report: dict) -> Response:
    """Render the PDF for an EXISTING signed report, so the PDF always shows the verdict seen on screen.

    The report's Evidence Passport must verify (otherwise anyone could obtain an official-looking PDF
    for an invented verdict).
    """
    passport_raw = report.get("passport")
    if not passport_raw:
        logger.error("render_report_pdf: Report JSON has no Evidence Passport.")
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Report JSON has no Evidence Passport.")
    try:
        result = VerificationResult.model_validate(report)
    except Exception as exc:
        logger.error(f"render_report_pdf: model_validate failed: {exc}")
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Report JSON is not a valid report: {exc}") from exc
    ok, reason, _ = check_report({k: v for k, v in report.items() if k != "passport"}, result.passport)
    if not ok:
        logger.warning(f"render_report_pdf: passport verification failed: {reason}")
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Evidence Passport invalid: {reason}")
    pdf_bytes = await run_in_threadpool(generate_pdf_report, result)
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=Verification_Report_{result.verification_id}.pdf"},
    )
