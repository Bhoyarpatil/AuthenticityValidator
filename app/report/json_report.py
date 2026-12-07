"""JSON verification report generation with privacy masking and Evidence Passport (R6, C4)."""
import uuid
from datetime import UTC, datetime

from app.core.masking import mask_data
from app.core.signing import signer
from app.models.page import DocumentBundle
from app.models.schemas import (
    ConfidenceBooster,
    DocumentMetadata,
    EvidencePassport,
    Finding,
    ReferenceComparison,
    RiskLevel,
    ScoreBreakdown,
    TrustLevel,
    VerificationResult,
)


def generate_json_report(
    bundle: DocumentBundle,
    risk_level: RiskLevel,
    confidence: float,
    trust_level: TrustLevel,
    highest_reason: str,
    why_not_higher: str,
    findings: list[Finding],
    boosters: list[ConfidenceBooster],
    explanation: str,
    breakdown: ScoreBreakdown | None = None,
    reference_comparison: ReferenceComparison | None = None,
    not_performed: list[str] | None = None,
    analysis_limitation: str | None = None,
    limitation_reason: str | None = None,
) -> VerificationResult:
    """Construct complete VerificationResult with privacy masking and Evidence Passport (C4)."""
    now = datetime.now(UTC)
    verification_id = f"av_{uuid.uuid4().hex[:12]}"

    metadata = DocumentMetadata(
        filename=bundle.filename,
        file_size_bytes=bundle.file_size_bytes,
        sha256=bundle.sha256,
        mime_type=bundle.mime_type,
        page_count=bundle.page_count,
        producer=bundle.metadata.get("pdf_meta", {}).get("producer"),
        creator=bundle.metadata.get("pdf_meta", {}).get("creator"),
        author=bundle.metadata.get("pdf_meta", {}).get("author"),
    )

    # Apply privacy masking across all finding evidences and metadata (R6)
    masked_findings = []
    for f in findings:
        masked_findings.append(Finding(
            id=f.id,
            title=f.title,
            severity=f.severity,
            evidence=mask_data(f.evidence),
            source=f.source,
            page=f.page,
            category=f.category,
            metadata=mask_data(f.metadata),
        ))

    masked_reference = None
    if reference_comparison is not None:
        masked_reference = ReferenceComparison.model_validate(mask_data(reference_comparison.model_dump()))

    # 1. Build partial result without passport
    partial_result = VerificationResult(
        verification_id=verification_id,
        timestamp=now,
        risk_level=risk_level,
        confidence=confidence,
        trust_level=trust_level,
        highest_trust_achieved_reason=highest_reason,
        why_not_higher_reason=why_not_higher,
        document_metadata=metadata,
        findings=masked_findings,
        confidence_boosters=boosters,
        explanation=mask_data(explanation),
        score_breakdown=breakdown,
        reference_comparison=masked_reference,
        not_performed=not_performed or [],
        analysis_limitation=analysis_limitation,
        limitation_reason=limitation_reason,
        passport=None,
    )

    # 2. Dump in json mode for deterministic serialization and hash calculation
    json_ready_dict = partial_result.model_dump(mode="json")

    # 3. Sign document and report hash to generate Evidence Passport (C4)
    passport: EvidencePassport = signer.sign_report(bundle.sha256, json_ready_dict)

    # 4. Attach passport and return complete result
    partial_result.passport = passport
    return partial_result
