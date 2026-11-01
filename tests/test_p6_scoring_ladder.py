"""Unit tests for Trust Ladder, Confidence Boosters, and Fusion Rules (P6, C1, C2)."""
from app.models.schemas import Finding, RiskLevel, Severity, TrustLevel
from app.scoring.boosters import generate_confidence_boosters
from app.scoring.fusion import compute_evidence_fusion
from app.scoring.trust_ladder import evaluate_trust_ladder


def test_trust_ladder_levels():
    """Verify Trust Ladder evaluation from L0 to L4 (C1)."""
    # L1: Internal consistency
    findings_l1 = [
        Finding(
            id="c1",
            title="Consistent",
            severity=Severity.INFO,
            evidence="OK",
            source="Internal Consistency Analysis",
        )
    ]
    level, highest_reason, _ = evaluate_trust_ladder(findings_l1, {})
    assert level == TrustLevel.L1

    # L2: Cryptographic evidence
    ctx_l2 = {"has_valid_digital_signature": True}
    level_l2, _, _ = evaluate_trust_ladder(findings_l1, ctx_l2)
    assert level_l2 == TrustLevel.L2

    # L3: Reference match
    ctx_l3 = {"reference_matched": True}
    level_l3, _, _ = evaluate_trust_ladder(findings_l1, ctx_l3)
    assert level_l3 == TrustLevel.L3

    # L4: Issuer confirmed
    ctx_l4 = {"issuer_confirmed": True}
    level_l4, _, _ = evaluate_trust_ladder(findings_l1, ctx_l4)
    assert level_l4 == TrustLevel.L4


def test_confidence_boosters_generation():
    """Verify actionable Confidence Boosters generation (C2)."""
    boosters = generate_confidence_boosters(TrustLevel.L1, [], {})
    assert len(boosters) > 0
    # Should recommend providing digital signature (L2) and genuine reference (L3)
    targets = [b.target_trust_level for b in boosters]
    assert TrustLevel.L2 in targets
    assert TrustLevel.L3 in targets


def test_hard_rules_determinism():
    """Verify hard rules deterministically force HIGH risk."""
    high_finding = Finding(
        id="checksum_fail",
        title="Verhoeff Checksum Failed",
        severity=Severity.HIGH,
        evidence="Mathematical checksum violation",
        source="Checksum Forensics",
    )
    risk, conf, _, _, _, explanation = compute_evidence_fusion([high_finding], {})
    assert risk == RiskLevel.HIGH
    assert conf >= 0.90
    assert "HIGH RISK DETECTED" in explanation

