"""Trust Ladder evaluation engine (C1).

A level is only awarded for evidence that was actually evaluated. Absence of contradictions alone never raises
the level: L1 requires that at least one consistency aspect (dates, mark arithmetic, checksum, period) was truly
evaluated on readable content.
"""
from typing import Any

from app.models.schemas import Finding, Severity, TrustLevel

_BLOCKING_CATEGORIES = ("consistency", "integrity", "reference", "cryptographic")


def _blocking(findings: list[Finding]) -> bool:
    """True if a finding contradicts authenticity strongly enough to forbid a higher trust level."""
    for f in findings:
        if f.severity == Severity.HIGH:
            return True
        if f.severity == Severity.MEDIUM and (f.category or "") in _BLOCKING_CATEGORIES:
            return True
    return False


def evaluate_trust_ladder(
    findings: list[Finding],
    context: dict[str, Any]
) -> tuple[TrustLevel, str, str]:
    """Evaluate the highest Trust Level achieved and why not higher (C1).

    Ladder:
    L0: Format Sanity (valid, parseable file)
    L1: Internal Consistency (something checkable was evaluated and is consistent)
    L2: Cryptographic Evidence (valid digital signature chaining to a configured trusted root)
    L3: Reference/Template Match (matches an independent genuine sample or registered template)
    L4: Issuer Confirmed (confirmed directly with the issuer via connector) - not implemented in this build
    """
    blocked = _blocking(findings)

    if context.get("issuer_confirmed", False) and not blocked:
        return (
            TrustLevel.L4,
            "Highest trust level (L4): Verification confirmed directly by issuing authority.",
            "Maximum trust level achieved."
        )

    if (context.get("template_matched", False) or context.get("reference_matched", False)) and not blocked:
        is_user_ref = context.get("user_reference_matched", False) and not context.get("template_matched", False)
        if is_user_ref:
            reason = "Level L3 (user reference): Document layout and fields match the reference you supplied (reference not independently verified)."
        else:
            reason = "Level L3 achieved: Document layout and fields match a verified template or independent genuine reference."
        return (
            TrustLevel.L3,
            reason,
            "To achieve Level L4 (Issuer-Confirmed) the issuer must confirm the document directly; no issuer "
            "connector is available in this build, so issuer verification was not performed."
        )

    if context.get("has_valid_digital_signature", False) and not blocked:
        return (
            TrustLevel.L2,
            "Level L2 achieved: the document carries a valid digital signature from a trusted signer and is "
            "unchanged since signing.",
            "To achieve Level L3, provide an independent genuine reference document or register a template "
            "for comparison."
        )

    evaluated = context.get("consistency_evaluated", [])
    if evaluated and not blocked:
        return (
            TrustLevel.L1,
            f"Level L1 achieved: the aspects that could be evaluated ({', '.join(evaluated)}) are internally "
            "consistent.",
            "To achieve Level L2, submit the original file with a valid digital signature from a trusted issuer. "
            "To achieve Level L3, supply an independent genuine reference or registered template."
        )

    if blocked:
        why = "Resolve the detected anomalies; a higher level requires a document without contradictions."
        reason = "Level L0: the file is readable, but contradictory evidence prevents any higher trust level."
    elif context.get("no_readable_text"):
        why = ("Nothing readable was extracted, so no consistency check could be evaluated. Provide a clearer scan "
               "(300 dpi or higher) or the original digital file.")
        reason = "Level L0: the file format is valid, but no content could be read and checked."
    else:
        why = ("The readable content contains no dates, mark tables or checksummed identifiers, so internal "
               "consistency could not be evaluated. Provide a signed original or a genuine reference.")
        reason = "Level L0: the file is syntactically valid and readable; nothing checkable was found in it."
    return TrustLevel.L0, reason, why
