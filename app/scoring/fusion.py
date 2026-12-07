"""Evidence scoring fusion engine (R2, R5, C1, C2).

Risk level is derived deterministically from finding severities (hard rules). The confidence number is an
*evidence-strength* score assembled from explicit, signed components that always sum to the displayed value.
It is NOT the probability that a document is genuine or forged.
"""
from dataclasses import dataclass
from typing import Any

from app.models.schemas import Finding, RiskLevel, ScoreBreakdown, ScoreComponent, Severity, TrustLevel
from app.scoring.trust_ladder import evaluate_trust_ladder

CONFIDENCE_MEANING = (
    "Evidence-strength score, not a probability. For LOW risk it rises with the Trust Ladder level actually reached "
    "(more independent verification = higher score); for MEDIUM/HIGH it reflects how strong the triggering evidence "
    "is. It never means 'percent chance the document is genuine'."
)

LEVEL_BASE = {TrustLevel.L0: 20, TrustLevel.L1: 40, TrustLevel.L2: 65, TrustLevel.L3: 80, TrustLevel.L4: 95}
LEVEL_CEILING = {TrustLevel.L0: 35, TrustLevel.L1: 65, TrustLevel.L2: 85, TrustLevel.L3: 92, TrustLevel.L4: 99}
MEDIUM_LEVEL_BONUS = {TrustLevel.L0: 0, TrustLevel.L1: 5, TrustLevel.L2: 15, TrustLevel.L3: 20, TrustLevel.L4: 25}
DEFAULT_HIGH_STRENGTH = 90

ISSUER_QUALIFIER = "The document has not been verified against the issuer."


@dataclass
class FusionResult:
    risk_level: RiskLevel
    confidence: float
    trust_level: TrustLevel
    highest_reason: str
    why_not_higher: str
    explanation: str
    breakdown: ScoreBreakdown
    analysis_limitation: str | None = None
    limitation_reason: str | None = None


def limitation_for(context: dict[str, Any]) -> tuple[str | None, str | None, int]:
    """Decide whether a no-finding result must be labelled LIMITED ANALYSIS.

    Returns (analysis_limitation, plain-language reason, confidence ceiling). A document with no independent
    anchor (valid signature, registered template, supplied reference, issuer confirmation) can only ever show
    that no tampering signal was found; consistent forgeries are indistinguishable from genuine files.
    """
    anchored = (
        context.get("has_valid_digital_signature", False)
        or context.get("template_matched", False)
        or context.get("reference_matched", False)
        or context.get("issuer_confirmed", False)
    )
    if anchored:
        return None, None, 100
    raster = str(context.get("bundle_extension", "")).lower() in (".png", ".jpg", ".jpeg")
    if raster and not context.get("has_exif", False):
        return (
            "LIMITED_ANALYSIS",
            "This is an image without camera metadata, a digital signature or an independent reference. Edits made "
            "before saving (or hidden by re-compression) cannot be reliably seen in this kind of file.",
            35,
        )
    return (
        "LIMITED_ANALYSIS",
        "No independent reference, registered template, digital signature or issuer confirmation was available, so a "
        "carefully made, internally consistent forgery cannot be told apart from a genuine document.",
        45,
    )


def _finalise(components: list[ScoreComponent], floor: int, ceiling: int) -> ScoreBreakdown:
    total = sum(c.points for c in components)
    if total > ceiling:
        components.append(ScoreComponent(
            signal="Ceiling for this evidence level", points=ceiling - total, kind="cap",
            detail=f"Score cannot exceed {ceiling} at this level of verification."))
        total = ceiling
    elif total < floor:
        components.append(ScoreComponent(signal="Minimum score", points=floor - total, kind="cap",
                                         detail=f"Score is never shown below {floor}."))
        total = floor
    return ScoreBreakdown(meaning=CONFIDENCE_MEANING, components=components, total_points=total)


def _evidence_strength(finding: Finding) -> int:
    return int(finding.metadata.get("evidence_strength", DEFAULT_HIGH_STRENGTH))


def compute_fusion_result(findings: list[Finding], context: dict[str, Any]) -> FusionResult:
    """Deterministic fusion of all findings into risk level, trust level, confidence and explanation."""
    trust_level, highest_reason, why_not_higher = evaluate_trust_ladder(findings, context)
    highs = [f for f in findings if f.severity == Severity.HIGH]
    mediums = [f for f in findings if f.severity == Severity.MEDIUM]

    # ---------------------------------------------------------------- HIGH (deterministic hard rules)
    if highs:
        primary = max(highs, key=_evidence_strength)
        comps = [ScoreComponent(signal=f"Hard-rule violation: {primary.title}", points=_evidence_strength(primary),
                                kind="base", detail=primary.source)]
        extra = min(6, 2 * (len(highs) - 1))
        if extra:
            comps.append(ScoreComponent(signal=f"{len(highs) - 1} additional independent hard-rule finding(s)",
                                        points=extra, kind="add"))
        breakdown = _finalise(comps, floor=5, ceiling=99)
        return FusionResult(
            RiskLevel.HIGH, breakdown.total_points / 100.0, TrustLevel.L0,
            "Format sanity passed (L0), but critical authenticity violations occurred.",
            "Resolve critical violations and submit an authentic, untampered document.",
            f"HIGH RISK DETECTED: {primary.title}. Evidence: {primary.evidence}", breakdown)

    # ---------------------------------------------------------------- MEDIUM
    if mediums:
        primary = mediums[0]
        weak_only = all((f.category or "") == "weak_image_signals" for f in mediums)
        comps = [ScoreComponent(signal="Warning-level evidence found", points=35, kind="base",
                                detail=f"{len(mediums)} medium-severity finding(s)")]
        bonus = MEDIUM_LEVEL_BONUS[trust_level]
        if bonus:
            comps.append(ScoreComponent(signal=f"Trust Ladder level {trust_level.value} reached", points=bonus,
                                        kind="add", detail="More independent evidence behind the assessment."))
        extra = min(10, 5 * (len(mediums) - 1))
        if extra:
            comps.append(ScoreComponent(signal="Additional independent warnings", points=extra, kind="add"))
        breakdown = _finalise(comps, floor=5, ceiling=55 if weak_only else 70)
        explanation = (
            f"MEDIUM RISK: {len(mediums)} warning(s) need manual review. Primary issue: {primary.title} - "
            f"{primary.evidence} These signals are indirect and do not by themselves prove forgery. {ISSUER_QUALIFIER}"
        )
        return FusionResult(RiskLevel.MEDIUM, breakdown.total_points / 100.0, trust_level, highest_reason,
                            why_not_higher, explanation, breakdown)

    # ---------------------------------------------------------------- UNVERIFIABLE
    unreadable = context.get("no_readable_text") or not context.get("has_substantial_text", True)
    if unreadable and trust_level in (TrustLevel.L0, TrustLevel.L1):
        reasons = []
        if context.get("ocr_unverifiable"):
            reasons.append("the OCR engine was unavailable or failed")
        reasons.append("no readable text could be extracted")
        comps = [ScoreComponent(signal="Nothing readable to analyse", points=10, kind="base",
                                detail="Content checks could not be performed.")]
        breakdown = _finalise(comps, floor=5, ceiling=20)
        return FusionResult(
            RiskLevel.UNVERIFIABLE, breakdown.total_points / 100.0, TrustLevel.L0,
            "Document format parsed (L0), but its content could not be read or verified.",
            "Provide a clearer scan (300 dpi or higher), install the OCR engine, or upload the original digital file.",
            "UNVERIFIABLE: there is not enough readable evidence to assess this document (" + "; ".join(reasons) +
            "). This is NOT a finding that the document is fake.", breakdown)

    # ---------------------------------------------------------------- LOW
    is_user_ref = context.get("user_reference_matched", False) and not context.get("template_matched", False)
    analysis_limitation, limitation_reason, limited_ceiling = limitation_for(context)
    is_limited_analysis = analysis_limitation is not None

    if is_limited_analysis:
        base_points = min(LEVEL_BASE[trust_level], limited_ceiling - 10)
        ceiling_points = min(LEVEL_CEILING[trust_level], limited_ceiling)
    elif trust_level == TrustLevel.L3 and is_user_ref:
        base_points = 68
        ceiling_points = 75
    else:
        base_points = LEVEL_BASE[trust_level]
        ceiling_points = LEVEL_CEILING[trust_level]

    comps = [ScoreComponent(signal=f"Trust Ladder level {trust_level.value} reached", points=base_points,
                            kind="base", detail=highest_reason)]
    evaluated = context.get("consistency_evaluated", [])
    if "checksum" in evaluated:
        comps.append(ScoreComponent(signal="Identifier checksum validated", points=4, kind="add",
                                    detail="Well-formed identifier (does not prove it was issued to this person)."))
    if "dates" in evaluated:
        comps.append(ScoreComponent(signal="Date logic evaluated and consistent", points=4, kind="add"))
    if "period" in evaluated:
        comps.append(ScoreComponent(signal="Date period evaluated and consistent", points=2, kind="add"))
    if "marks_arithmetic" in evaluated:
        comps.append(ScoreComponent(signal="Mark totals and percentage recomputed and consistent", points=6,
                                    kind="add"))
    if context.get("text_is_native"):
        comps.append(ScoreComponent(signal="Text read from the digital text layer", points=3, kind="add",
                                    detail="No OCR uncertainty."))
    if context.get("ocr_low_confidence"):
        comps.append(ScoreComponent(signal="Low OCR confidence", points=-6, kind="subtract",
                                    detail="Digits and dates may have been misread."))
    if any(f.metadata.get("evaluated") and f.category == "weak_image_signals" for f in findings):
        comps.append(ScoreComponent(signal="Pixel-level detectors found nothing", points=2, kind="add",
                                    detail="Weak evidence only."))
    errors = [f for f in findings if f.id.endswith("check_error")]
    if errors:
        comps.append(ScoreComponent(signal=f"{len(errors)} check(s) failed to run", points=-5 * len(errors),
                                    kind="subtract"))
    breakdown = _finalise(comps, floor=5, ceiling=ceiling_points)

    checked = ", ".join(evaluated) if evaluated else "nothing checkable was found"
    if is_limited_analysis:
        explanation = (
            f"LOW RISK (LIMITED ANALYSIS): no tampering signals were found by the automated checks ({checked}), "
            f"but this does not show the document is genuine. {limitation_reason} {ISSUER_QUALIFIER}"
        )
    elif trust_level == TrustLevel.L4:
        explanation = "LOW RISK: the document was confirmed directly by its issuer."
    elif trust_level == TrustLevel.L3:
        if is_user_ref:
            explanation = (f"LOW RISK (matches supplied reference): no tampering signals were found and the document "
                           f"matches the reference you supplied (reference not independently verified). {ISSUER_QUALIFIER}")
        else:
            explanation = (f"LOW RISK: no tampering signals were found and the document is consistent with the verified "
                           f"registered template. {ISSUER_QUALIFIER}")
    elif trust_level == TrustLevel.L2:
        explanation = (f"LOW RISK: the document carries a valid digital signature from a trusted signer and has not "
                       f"been modified since signing. {ISSUER_QUALIFIER}")
    elif trust_level == TrustLevel.L1:
        explanation = (f"LOW RISK: no tampering signals were found by the automated checks, but the document has "
                       f"not been verified against the issuer. Level L1 means only that the aspects checked "
                       f"({checked}) are internally consistent; it does not show the document is genuine.")
    else:
        explanation = (f"LOW RISK (limited verification): no tampering signals were found by the automated checks, "
                       f"but too little checkable content was available to reach even Level L1 ({checked}), and the "
                       f"document has not been verified against the issuer. This is not a confirmation that the "
                       f"document is genuine.")
    return FusionResult(RiskLevel.LOW, breakdown.total_points / 100.0, trust_level, highest_reason, why_not_higher,
                        explanation, breakdown, analysis_limitation=analysis_limitation,
                        limitation_reason=limitation_reason)


def compute_evidence_fusion(
    findings: list[Finding],
    context: dict[str, Any]
) -> tuple[RiskLevel, float, TrustLevel, str, str, str]:
    """Backward-compatible tuple wrapper around :func:`compute_fusion_result`."""
    r = compute_fusion_result(findings, context)
    return r.risk_level, r.confidence, r.trust_level, r.highest_reason, r.why_not_higher, r.explanation
