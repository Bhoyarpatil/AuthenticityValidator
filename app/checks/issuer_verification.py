"""Issuer verification (Trust Ladder L4) - honest status reporting and clean connector interface.

Defines a clean abstract interface `BaseIssuerConnector` so real external registries (e.g. DigiLocker,
university registries) can be plugged in without modification to core pipeline code.

No live issuer connector is configured in this build; this check always reports "not performed" and
ensures Trust Ladder L4 is NEVER reached without positive confirmation from an active connector.
"""
from abc import ABC, abstractmethod
from typing import Any

from app.checks.base import BaseCheck
from app.config import settings
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class BaseIssuerConnector(ABC):
    """Abstract connector interface for verifying documents directly against issuing authorities."""

    @property
    @abstractmethod
    def connector_id(self) -> str:
        """Unique identifier for the connector (e.g. 'digilocker', 'academic_registry')."""
        pass

    @abstractmethod
    def verify_document(self, bundle: DocumentBundle, context: dict[str, Any]) -> dict[str, Any]:
        """Verify the document with the issuer.

        Returns a dictionary with at minimum:
        {
            "confirmed": bool,        # True if and only if issuer confirmed authenticity
            "issuer_name": str,       # Official authority name
            "evidence": str,          # Details / record ID from issuer
            "metadata": dict          # Optional connector-specific metadata
        }
        """
        pass


class IssuerVerificationCheck(BaseCheck):
    """Reports that issuer confirmation (L4) was not performed unless an active connector confirms it."""

    id = "issuer_verification"
    name = "Issuer Verification (L4)"
    category = "issuer"
    weight = 0.0
    applies_to = ["*"]
    priority = 95

    def __init__(self, connector: BaseIssuerConnector | None = None) -> None:
        self.connector = connector

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        # If an active connector is plugged in, query it
        if self.connector is not None:
            try:
                res = self.connector.verify_document(bundle, context)
                if res.get("confirmed", False):
                    context["issuer_confirmed"] = True
                    return [self.create_finding(
                        "issuer_confirmed",
                        f"Issuer Confirmed: {res.get('issuer_name', 'Authorized Issuer')}",
                        Severity.INFO,
                        f"Authenticity directly confirmed by issuing authority. {res.get('evidence', '')}",
                        metadata={"issuer_record": res.get("metadata", {}), "trust_l4_achieved": True}
                    )]
                else:
                    return [self.create_finding(
                        "issuer_unconfirmed",
                        "Issuer Could Not Confirm Document",
                        Severity.MEDIUM,
                        f"Issuer connector queried, but issuer did not confirm this record: {res.get('evidence', '')}",
                        metadata={"connector": self.connector.connector_id}
                    )]
            except Exception as exc:
                return [self.create_finding(
                    "issuer_error",
                    "Issuer Query Failed (Unverifiable)",
                    Severity.INFO,
                    f"Outbound query to issuer failed ({exc}). Status: UNVERIFIABLE.",
                    metadata={"unverifiable": True}
                )]

        # No connector configured -> always report not performed, never raise to L4
        context["issuer_confirmed"] = False
        if settings.ENABLE_QR_ISSUER_CONNECTOR and settings.ENABLE_NETWORK_CHECKS:
            reason = "an issuer connector is enabled but no issuer-specific integration is implemented in this build"
        elif context.get("qr_verification_url"):
            reason = "a verification URL was found in the QR code, but outbound issuer checks are disabled"
        else:
            reason = "no issuer connector is configured"
        return [self.create_finding(
            "not_performed", "Issuer Verification: Not Performed", Severity.INFO,
            f"The document was NOT verified with its issuer ({reason}). Without issuer confirmation the result "
            "cannot establish that the document is genuine.",
            metadata={"not_performed": True})]

