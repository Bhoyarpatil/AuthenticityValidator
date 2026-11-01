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
    RiskLevel,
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
        masked_f = Finding(
            id=f.id,
            title=f.title,
            severity=f.severity,
            evidence=mask_data(f.evidence),
            source=f.source,
            page=f.page,
            metadata=mask_data(f.metadata),
        )
        masked_findings.append(masked_f)

    masked_explanation = mask_data(explanation)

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
        explanation=masked_explanation,
        passport=None,
    )

    # 2. Dump in json mode for deterministic serialization and hash calculation
    json_ready_dict = partial_result.model_dump(mode="json")

    # 3. Sign document and report hash to generate Evidence Passport (C4)
    passport: EvidencePassport = signer.sign_report(bundle.sha256, json_ready_dict)

    # 4. Attach passport and return complete result
    partial_result.passport = passport
    return partial_result
