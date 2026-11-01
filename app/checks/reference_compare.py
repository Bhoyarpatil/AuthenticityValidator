"""Reference document comparison check (R4, C1)."""
from typing import Any

from rapidfuzz import fuzz

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class ReferenceCompareCheck(BaseCheck):
    """Compares document against a user-supplied genuine reference document (R4, C1)."""

    id = "reference_compare"
    name = "Reference Document Comparison"
    category = "reference"
    weight = 1.5
    applies_to = ["*"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        ref_bundle: DocumentBundle = context.get("reference_bundle")

        if not ref_bundle:
            findings.append(
                self.create_finding(
                    "no_reference",
                    "No Genuine Reference Supplied",
                    Severity.INFO,
                    "No genuine baseline reference document was provided for comparative differential analysis.",
                )
            )
            return findings

        # 1. Structural Comparison: Page count
        if bundle.page_count != ref_bundle.page_count:
            findings.append(
                self.create_finding(
                    "ref_page_mismatch",
                    "Page Count Discrepancy Against Reference",
                    Severity.HIGH,
                    f"Uploaded document has {bundle.page_count} pages, but genuine reference has {ref_bundle.page_count} pages.",
                    metadata={"doc_pages": bundle.page_count, "ref_pages": ref_bundle.page_count}
                )
            )

        # 2. Textual Similarity
        text_sim = fuzz.ratio(bundle.full_text.lower(), ref_bundle.full_text.lower())

        # 3. Critical Field Comparison (e.g. ID, Names)
        doc_fields = context.get("extracted_fields", {})
        ref_fields = ref_bundle.metadata.get("extracted_fields", {})

        field_mismatches = []
        for key in ("id_number", "name", "date"):
            doc_vals = doc_fields.get(key, [])
            ref_vals = ref_fields.get(key, [])
            if doc_vals and ref_vals:
                # If reference has field that document contradicts
                best_sim = max(fuzz.ratio(d.lower(), r.lower()) for d in doc_vals for r in ref_vals)
                if best_sim < 60:
                    field_mismatches.append(f"{key} (doc: {doc_vals[0]} vs ref: {ref_vals[0]})")

        if field_mismatches:
            # HARD RULE: Reference mismatch on critical fields => at least HIGH!
            findings.append(
                self.create_finding(
                    "ref_field_mismatch",
                    "Critical Field Conflict With Genuine Reference",
                    Severity.HIGH,
                    f"Critical fields differ from genuine reference sample: {'; '.join(field_mismatches)}.",
                    metadata={"mismatches": field_mismatches}
                )
            )
        elif text_sim >= 85:
            # Reached L3 in Trust Ladder
            context["reference_matched"] = True
            findings.append(
                self.create_finding(
                    "ref_match_verified",
                    "Matches Genuine Reference Document",
                    Severity.INFO,
                    f"Document layout and textual structure match genuine reference (similarity: {text_sim:.1f}%). "
                    "Qualifies for Trust Ladder Level L3.",
                    metadata={"similarity": text_sim, "trust_l3_achieved": True}
                )
            )

        return findings
