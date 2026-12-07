"""Document DNA near-duplicate forensic check (C5)."""
from typing import Any

from app.checks.base import BaseCheck
from app.core.doc_dna import dna_registry
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class DocumentDnaCheck(BaseCheck):
    """Detects near-duplicate document submissions with altered fields (C5)."""

    id = "doc_dna"
    name = "Document DNA Registry"
    category = "reference"
    weight = 1.0
    applies_to = ["*"]
    priority = 85

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        result = dna_registry.inspect_and_record(bundle)

        if not result.get("enabled"):
            findings.append(
                self.create_finding(
                    "dna_disabled",
                    "Document DNA Registry Inactive",
                    Severity.INFO,
                    "Document DNA near-duplicate indexing is disabled by configuration.",
                )
            )
            return findings

        if result.get("has_near_duplicate"):
            matches = result.get("matches", [])
            for m in matches:
                findings.append(
                    self.create_finding(
                        f"near_duplicate_{m['prior_sha256'][:8]}",
                        "Near-Duplicate Document Submission Detected",
                        Severity.MEDIUM,
                        f"Document DNA matches an earlier submission ({m['prior_sha256'][:8]}...) with altered content! "
                        f"Visual match: {m['visual_match']}, Text structure match: {m['text_match']}.",
                        metadata={"prior_sha256": m["prior_sha256"]}
                    )
                )
        else:
            findings.append(
                self.create_finding(
                    "dna_unique",
                    "Unique Document DNA Profile",
                    Severity.INFO,
                    "Document DNA profile is unique; no prior near-duplicate submissions recorded.",
                )
            )

        return findings
