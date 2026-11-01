"""Confidence Boosters generator providing actionable trust elevation steps (C2)."""
from typing import Any

from app.models.schemas import ConfidenceBooster, Finding, Severity, TrustLevel


def generate_confidence_boosters(
    trust_level: TrustLevel,
    findings: list[Finding],
    context: dict[str, Any]
) -> list[ConfidenceBooster]:
    """Generate concrete, actionable inputs to elevate document trust level (C2)."""
    boosters: list[ConfidenceBooster] = []

    # If document has high severity findings
    has_high = any(f.severity == Severity.HIGH for f in findings)
    if has_high:
        boosters.append(
            ConfidenceBooster(
                booster_id="resolve_high_anomalies",
                target_trust_level=TrustLevel.L1,
                recommendation="Provide the original untampered digital document directly from the issuer.",
                benefit="Eliminates detected structural, cryptographic, or logical contradictions."
            )
        )
        return boosters

    # Trust level specific boosters
    if trust_level == TrustLevel.L0:
        boosters.append(
            ConfidenceBooster(
                booster_id="provide_complete_metadata",
                target_trust_level=TrustLevel.L1,
                recommendation="Provide the original electronic document with intact metadata and unredacted dates.",
                benefit="Enables full chronological consistency and mathematical checksum verification."
            )
        )

    if trust_level in (TrustLevel.L0, TrustLevel.L1):
        if not context.get("has_valid_digital_signature"):
            boosters.append(
                ConfidenceBooster(
                    booster_id="provide_digitally_signed_pdf",
                    target_trust_level=TrustLevel.L2,
                    recommendation="Obtain and submit the digitally signed PDF containing an intact X.509 cryptographic signature.",
                    benefit="Elevates trust to Level L2 via mathematical proof of document integrity and issuer identity."
                )
            )
        if not context.get("has_verifiable_qr"):
            boosters.append(
                ConfidenceBooster(
                    booster_id="provide_qr_coded_copy",
                    target_trust_level=TrustLevel.L2,
                    recommendation="Ensure the document includes an official machine-readable QR verification code.",
                    benefit="Allows automated cryptographic payload decoding."
                )
            )

    if trust_level in (TrustLevel.L0, TrustLevel.L1, TrustLevel.L2):
        if not context.get("reference_matched"):
            boosters.append(
                ConfidenceBooster(
                    booster_id="upload_genuine_reference",
                    target_trust_level=TrustLevel.L3,
                    recommendation="Upload a known genuine reference document or sample certificate from the same issuer.",
                    benefit="Unlocks Level L3 trust through differential field and layout comparative analysis."
                )
            )
        if not context.get("template_matched"):
            boosters.append(
                ConfidenceBooster(
                    booster_id="register_template",
                    target_trust_level=TrustLevel.L3,
                    recommendation="Register an official layout template for this certificate type in the Template Registry.",
                    benefit="Guarantees alignment against authorized organizational layout signatures."
                )
            )

    if trust_level in (TrustLevel.L0, TrustLevel.L1, TrustLevel.L2, TrustLevel.L3):
        boosters.append(
            ConfidenceBooster(
                booster_id="enable_issuer_connector",
                target_trust_level=TrustLevel.L4,
                recommendation="Enable network connectivity and issuer verification connector to query issuing registry.",
                benefit="Achieves maximum Level L4 Trust through direct real-time issuer confirmation."
            )
        )

    return boosters
