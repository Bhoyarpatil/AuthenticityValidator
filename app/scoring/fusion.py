"""Multi-category evidence scoring fusion engine (R2, R5, C1, C2)."""
from typing import Any

from app.models.schemas import Finding, RiskLevel, Severity, TrustLevel
from app.scoring.trust_ladder import evaluate_trust_ladder

# Category fusion weights
CATEGORY_WEIGHTS = {
    "cryptographic": 1.5,
    "integrity": 1.3,
    "consistency": 1.2,
    "reference": 1.2,
    "structure": 1.0,
    "semantic": 0.9,
    "weak_image_signals": 0.4,  # Strictly capped weak signals
}


def compute_evidence_fusion(
    findings: list[Finding],
    context: dict[str, Any]
) -> tuple[RiskLevel, float, TrustLevel, str, str, str]:
    """Execute fusion over all check findings and apply deterministic scoring rules.

    Returns:
    (risk_level, confidence, trust_level, highest_trust_reason, why_not_higher_reason, explanation)
    """
    # 1. Evaluate Trust Ladder
    trust_level, highest_reason, why_not_higher = evaluate_trust_ladder(findings, context)

    # 2. Check for UNVERIFIABLE condition (R2, R5)
    [f for f in findings if f.metadata.get("unverifiable", False)]
    has_substantial_text = context.get("has_substantial_text", True)
    has_high = any(f.severity == Severity.HIGH for f in findings)
    has_medium = any(f.severity == Severity.MEDIUM for f in findings)

    # If OCR was required but missing, and no other evidence could be evaluated
    if context.get("ocr_unverifiable", False) and not has_high and not has_medium and not has_substantial_text:
        return (
            RiskLevel.UNVERIFIABLE,
            0.30,
            TrustLevel.L0,
            "Document format parsed (L0), but textual and forensic content could not be verified.",
            "Install Tesseract OCR or upload original digital document to enable verification.",
            "Insufficient evidence to verify document authenticity. Optical character recognition "
            "was required for this scanned image but the OCR engine is not configured."
        )

    # 3. Check Deterministic HARD RULES
    # Hard Rule 1: Signature invalid / digest tampered
    # Hard Rule 2: Mathematical checksum failed (Verhoeff / GSTIN)
    # Hard Rule 3: Reference mismatch on critical fields
    # Hard Rule 4: Post-signature text modification or embedded JS
    hard_violations = [f for f in findings if f.severity == Severity.HIGH]

    if hard_violations:
        primary_violation = hard_violations[0]
        explanation = (
            f"HIGH RISK DETECTED: {primary_violation.title}. "
            f"Evidence: {primary_violation.evidence}"
        )
        return (
            RiskLevel.HIGH,
            0.95,
            TrustLevel.L0,
            "Format sanity passed (L0), but critical authenticity violations occurred.",
            "Resolve critical violations and submit authentic untampered document.",
            explanation
        )

    # 4. Check for MEDIUM severity concerns
    # Weak image signals (copy-move, ELA) and metadata warnings can ONLY produce MEDIUM
    medium_findings = [f for f in findings if f.severity == Severity.MEDIUM]
    if medium_findings:
        primary_concern = medium_findings[0]
        explanation = (
            f"MEDIUM RISK: Potential document anomalies detected ({len(medium_findings)} warning(s)). "
            f"Primary issue: {primary_concern.title} - {primary_concern.evidence}"
        )
        return (
            RiskLevel.MEDIUM,
            0.75,
            trust_level,
            highest_reason,
            why_not_higher,
            explanation
        )

    # 5. LOW RISK (Authentic / Genuine verification)
    confidence = 0.90
    if trust_level in (TrustLevel.L2, TrustLevel.L3, TrustLevel.L4):
        confidence = 0.98
    elif trust_level == TrustLevel.L1:
        confidence = 0.92

    explanation = (
        f"LOW RISK: Document passed all authenticity, consistency, and structural integrity checks. "
        f"No signs of tampering, fabrication, or digital manipulation were detected. "
        f"{highest_reason}"
    )

    return (
        RiskLevel.LOW,
        confidence,
        trust_level,
        highest_reason,
        why_not_higher,
        explanation
    )
