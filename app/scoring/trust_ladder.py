"""Trust Ladder evaluation engine (C1)."""
from typing import Any

from app.models.schemas import Finding, Severity, TrustLevel


def evaluate_trust_ladder(
    findings: list[Finding],
    context: dict[str, Any]
) -> tuple[TrustLevel, str, str]:
    """Evaluate the highest Trust Level achieved and why not higher (C1).

    Ladder:
    L0: Format Sanity (Valid parseable file)
    L1: Internal Consistency (Dates, numbers, checksums valid)
    L2: Cryptographic Evidence (Valid PDF signature or verifiable QR payload)
    L3: Reference/Template Match (Matches genuine sample or registered template)
    L4: Issuer Confirmed (Confirmed directly with issuer via connector)
    """
    has_high = any(f.severity == Severity.HIGH for f in findings)

    # Check L4: Issuer Connector
    if context.get("issuer_confirmed", False) and not has_high:
        return (
            TrustLevel.L4,
            "Highest trust level (L4): Verification confirmed directly by issuing authority.",
            "Maximum trust level achieved."
        )

    # Check L3: Reference or Template Match
    if (context.get("reference_matched", False) or context.get("template_matched", False)) and not has_high:
        why_not_higher = (
            "To achieve Level L4 (Issuer-Confirmed), enable the issuer connector or obtain direct "
            "cryptographic verification from the issuing authority registry."
        )
        return (
            TrustLevel.L3,
            "Level L3 achieved: Document layout and fields match genuine baseline reference or registered template.",
            why_not_higher
        )

    # Check L2: Cryptographic Evidence (Valid signature or QR cryptographic proof)
    if (context.get("has_valid_digital_signature", False) or context.get("has_verifiable_qr", False)) and not has_high:
        why_not_higher = (
            "To achieve Level L3, provide a genuine reference document or register an authentic "
            "baseline template for comparative differential analysis."
        )
        return (
            TrustLevel.L2,
            "Level L2 achieved: Document incorporates verifiable cryptographic evidence (valid digital signature or QR data).",
            why_not_higher
        )

    # Check L1: Internal Consistency
    has_consistency_fail = any(
        f.severity in (Severity.HIGH, Severity.MEDIUM) and f.source in ("Internal Consistency Analysis", "Checksum Forensics")
        for f in findings
    )
    if not has_consistency_fail and not has_high:
        why_not_higher = (
            "To achieve Level L2 (Cryptographic Evidence), submit an original file with a valid PDF "
            "digital signature or an embedded verifiable QR code."
        )
        return (
            TrustLevel.L1,
            "Level L1 achieved: Document exhibits internal logical, chronological, and format consistency.",
            why_not_higher
        )

    # Default L0: Format Sanity
    return (
        TrustLevel.L0,
        "Level L0 achieved: Document is syntactically well-formed and readable, but lacks cryptographic proof or consistency guarantees.",
        "To achieve higher trust levels, resolve detected anomalies, verify field consistency, or provide digital cryptographic evidence."
    )
