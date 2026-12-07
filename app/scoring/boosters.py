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

    if context.get("ocr_unverifiable") or context.get("no_readable_text"):
        boosters.append(
            ConfidenceBooster(
                booster_id="provide_readable_copy",
                target_trust_level=TrustLevel.L1,
                recommendation="Upload a sharper scan (300 dpi or higher) or the original digital file, and make "
                               "sure the OCR engine (Tesseract with eng+hin+mar) is installed.",
                benefit="Allows dates, figures and identifiers to be read and checked for consistency."
            )
        )

    if trust_level == TrustLevel.L0 and not context.get("no_readable_text"):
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
                    recommendation="Obtain and submit the digitally signed PDF containing an intact X.509 "
                                   "signature from a trusted issuer (configure TRUSTED_CA_CERT_DIR for its root).",
                    benefit="Elevates trust to Level L2 via mathematical proof that the document is unchanged "
                            "since the issuer signed it."
                )
            )

    if trust_level in (TrustLevel.L0, TrustLevel.L1, TrustLevel.L2):
        if not context.get("reference_matched"):
            comparison = context.get("reference_comparison")
            status = getattr(comparison, "status", "not_supplied")
            advice = {
                "identical_file": "The reference you supplied is the same file as the upload; supply a separate, "
                                  "known-genuine document of the same type.",
                "type_mismatch": "The reference you supplied is a different document type; supply a known-genuine "
                                 "document of the same type from the same issuer.",
                "unreadable": "The reference could not be read; supply a clearer copy.",
                "compared_differences": "The reference disagrees with the upload; confirm that the reference is "
                                        "genuine and is a copy of the same document.",
                "compared_inconclusive": "The reference had too little comparable content; supply a fuller sample.",
            }.get(status, "Upload a known genuine reference document or sample certificate from the same issuer.")
            boosters.append(
                ConfidenceBooster(
                    booster_id="upload_genuine_reference",
                    target_trust_level=TrustLevel.L3,
                    recommendation=advice,
                    benefit="Unlocks Level L3 trust through differential field and layout comparative analysis."
                )
            )
        if not context.get("template_matched"):
            boosters.append(
                ConfidenceBooster(
                    booster_id="register_template",
                    target_trust_level=TrustLevel.L3,
                    recommendation="Register an official layout template for this certificate type in the "
                                   "Template Registry.",
                    benefit="Allows comparison against an authorised organisational layout."
                )
            )

    if trust_level in (TrustLevel.L0, TrustLevel.L1, TrustLevel.L2, TrustLevel.L3):
        boosters.append(
            ConfidenceBooster(
                booster_id="enable_issuer_connector",
                target_trust_level=TrustLevel.L4,
                recommendation="Verify directly with the issuing institution (an issuer connector is not "
                               "implemented in this build).",
                benefit="Direct issuer confirmation is the only way to reach Level L4."
            )
        )

    return boosters
