"""Template Registry matching check (C6, C1)."""
from typing import Any

from app.checks.base import BaseCheck
from app.core.template_registry import template_registry
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class TemplateMatchCheck(BaseCheck):
    """Compares document against registered genuine layout signatures (C6)."""

    id = "template_match"
    name = "Template Registry Matching"
    category = "reference"
    weight = 1.3
    applies_to = ["*"]
    priority = 80

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []

        if len(bundle.full_text.strip()) < 30:
            return [self.create_finding(
                "template_not_evaluable", "Template Matching: Not Performed (No Readable Text)", Severity.INFO,
                "No readable text was available, so the document could not be compared with registered templates.",
                metadata={"not_performed": True})]

        # Find best matching registered template
        match = template_registry.match_template(bundle.full_text, bundle.page_count)

        if match:
            score = match["match_score"]
            template_name = match["name"]

            if score >= 80.0:
                context["template_matched"] = True
                findings.append(
                    self.create_finding(
                        f"template_matched_{match['template_id']}",
                        f"Matches Registered Template: {template_name}",
                        Severity.INFO,
                        f"Document satisfies registered genuine layout template '{template_name}' "
                        f"({score:.1f}% anchor match). Qualifies for Trust Ladder Level L3.",
                        metadata={"template": match, "trust_l3_achieved": True}
                    )
                )
            else:
                findings.append(
                    self.create_finding(
                        f"template_partial_{match['template_id']}",
                        f"Partial Match With Template: {template_name}",
                        Severity.LOW,
                        f"Document shares layout characteristics with '{template_name}' ({score:.1f}% match), "
                        "but some expected layout anchors are altered.",
                        metadata={"template": match}
                    )
                )
        else:
            findings.append(
                self.create_finding(
                    "no_template_match",
                    "No Registered Template Match",
                    Severity.INFO,
                    "Document does not match any registered genuine layout templates in the local registry.",
                )
            )

        return findings
