"""Unit tests for Trust Ladder, Confidence Boosters, and Fusion Rules (P6, C1, C2)."""
from app.models.schemas import Finding, RiskLevel, Severity, TrustLevel
from app.scoring.boosters import generate_confidence_boosters
from app.scoring.fusion import compute_evidence_fusion
from app.scoring.trust_ladder import evaluate_trust_ladder


def test_trust_ladder_levels():
    """Verify Trust Ladder evaluation from L0 to L4 (C1)."""
    # L1: Internal consistency (requires at least one evaluated aspect)
    findings_l1 = [
        Finding(
            id="c1",
            title="Consistent",
            severity=Severity.INFO,
            evidence="OK",
            source="Internal Consistency Analysis",
            metadata={"evaluated": True},
        )
    ]
    ctx_l1 = {"consistency_evaluated": ["dates"]}
    level, highest_reason, _ = evaluate_trust_ladder(findings_l1, ctx_l1)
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


def test_issuer_verification_cannot_reach_l4_without_connector():
    """Verify that Issuer Verification check reports not_performed and NEVER raises ladder to L4 without connector."""
    from app.checks.issuer_verification import IssuerVerificationCheck, BaseIssuerConnector
    from app.models.page import DocumentBundle, Page

    bundle = DocumentBundle(
        raw_bytes=b"", filename="doc.pdf", extension=".pdf", mime_type="application/pdf",
        sha256="abc", file_size_bytes=100,
        pages=[Page(page_number=1, width=100, height=100, text="Sample document text")]
    )

    # Without connector
    check = IssuerVerificationCheck()
    ctx = {"consistency_evaluated": ["dates"]}
    findings = check.run(bundle, ctx)

    assert any(f.id == "issuer_verification_not_performed" for f in findings)
    assert ctx.get("issuer_confirmed") is not True

    # Ladder evaluation must NOT reach L4
    level, highest_reason, why_not_higher = evaluate_trust_ladder(findings, ctx)
    assert level != TrustLevel.L4
    assert level == TrustLevel.L1  # only consistency achieved
    assert any(f.metadata.get("not_performed") is True for f in findings)
    assert "NOT verified with its issuer" in findings[0].evidence

    # With a mock confirmed connector
    class MockSuccessConnector(BaseIssuerConnector):
        @property
        def connector_id(self) -> str:
            return "mock_registry"
        def verify_document(self, b, c):
            return {"confirmed": True, "issuer_name": "State University", "evidence": "Record #99281 confirmed"}

    check_with_conn = IssuerVerificationCheck(connector=MockSuccessConnector())
    ctx_conn = {"consistency_evaluated": ["dates"]}
    findings_conn = check_with_conn.run(bundle, ctx_conn)
    assert ctx_conn.get("issuer_confirmed") is True
    level_conn, _, _ = evaluate_trust_ladder(findings_conn, ctx_conn)
    assert level_conn == TrustLevel.L4

