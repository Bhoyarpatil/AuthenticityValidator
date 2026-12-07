"""Base Check class definition for auto-discoverable plug-in checks (C9)."""
from abc import ABC, abstractmethod
from typing import Any

from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class BaseCheck(ABC):
    """Abstract base class for all authenticity checks."""

    id: str = "base_check"
    name: str = "Base Check"
    category: str = "general"
    weight: float = 1.0
    applies_to: list[str] = ["*"]  # Extensions like [".pdf"], or ["*"] for all
    priority: int = 50  # Lower runs first; reference/template checks run last (need enriched data)

    def can_handle(self, extension: str) -> bool:
        """Check if this check applies to the document extension."""
        return "*" in self.applies_to or extension.lower() in self.applies_to

    @abstractmethod
    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        """Execute the check against the document bundle.

        Returns a list of Findings (can be empty if no anomalies detected).
        """
        pass

    def create_finding(
        self,
        finding_id: str,
        title: str,
        severity: Severity,
        evidence: str,
        page: int = None,
        metadata: dict[str, Any] = None,
    ) -> Finding:
        """Convenience factory for creating a structured Finding."""
        return Finding(
            id=f"{self.id}_{finding_id}",
            title=title,
            severity=severity,
            evidence=evidence,
            source=self.name,
            page=page,
            category=self.category,
            metadata=metadata or {},
        )
