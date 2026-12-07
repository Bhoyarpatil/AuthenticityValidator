"""Reference document comparison check (R4, C1).

Order of reasoning (each step produces an explicit finding, nothing is silently ignored):
  1. no reference            -> "not performed"
  2. identical bytes         -> "not an independent reference", no trust gain
  3. unreadable either side  -> "not performed"
  4. different doc type      -> MEDIUM mismatch finding
  5. same type               -> layout comparison (label structure + visual) and field-by-field comparison;
                                conflicts in critical fields raise HIGH; a clean, sufficiently large match grants L3.
"""
import re
from typing import Any

import numpy as np
from PIL import Image, ImageFilter
from rapidfuzz import fuzz

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, ReferenceComparison, Severity

MIN_TEXT_CHARS = 30
LABEL_MATCH_THRESHOLD = 85
LAYOUT_SAME_TEMPLATE = 70.0   # label-structure similarity needed to treat two docs as the same layout
LAYOUT_DIFFERENT = 50.0       # below this (same type) the layout is reported as different
MIN_COMPARABLE_FIELDS = 3     # matched fields needed before a reference can raise the trust level
CRITICAL_FIELDS = ("name", "id_number", "total_marks", "dob")
DATE_FIELDS = ("issue_date", "expiry_date")

_ASSUMPTION = (" This assumes the reference is a genuine copy of the same document; if it is a sample belonging to "
               "a different holder, holder-specific values are expected to differ.")


def _norm_value(value: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F.]+", "", value.lower())


def _values_equal(a: str, b: str) -> bool:
    na, nb = _norm_value(a), _norm_value(b)
    if na == nb:
        return True
    if re.search(r"\d", na) or re.search(r"\d", nb):
        return False  # numbers/dates/IDs must match exactly
    return fuzz.ratio(na, nb) >= 90


def _ink_grid(img: Image.Image, size: tuple[int, int] = (48, 64)) -> np.ndarray:
    gray = img.convert("L").filter(ImageFilter.GaussianBlur(radius=max(1, img.width // 200)))
    arr = 255.0 - np.asarray(gray.resize(size, Image.BILINEAR), dtype=np.float32)
    return arr - arr.mean()


def visual_similarity(a: DocumentBundle, b: DocumentBundle) -> float | None:
    """Normalised correlation (0-100) of the coarse ink-density layout of page 1 of both documents."""
    ia = next((p.image for p in a.pages if p.image is not None), None)
    ib = next((p.image for p in b.pages if p.image is not None), None)
    if ia is None or ib is None:
        return None
    ga, gb = _ink_grid(ia), _ink_grid(ib)
    denom = float(np.linalg.norm(ga) * np.linalg.norm(gb))
    if denom == 0:
        return None
    return max(0.0, float(np.sum(ga * gb) / denom)) * 100.0


def label_structure_similarity(rows_a: list[dict[str, str]], rows_b: list[dict[str, str]]) -> float | None:
    labels_a = sorted({r["label"] for r in rows_a})
    labels_b = sorted({r["label"] for r in rows_b})
    if len(labels_a) < 2 or len(labels_b) < 2:
        return None
    matched = sum(1 for la in labels_a if any(fuzz.token_set_ratio(la, lb) >= LABEL_MATCH_THRESHOLD for lb in labels_b))
    return 200.0 * matched / (len(labels_a) + len(labels_b))


def compare_fields(rows_a: list[dict[str, str]], rows_b: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Field-by-field comparison keyed by fuzzy-matched labels."""
    results: list[dict[str, Any]] = []
    used_b: set[int] = set()
    for ra in rows_a:
        best_idx, best_score = None, 0
        for idx, rb in enumerate(rows_b):
            if idx in used_b:
                continue
            score = fuzz.token_set_ratio(ra["label"], rb["label"])
            if score > best_score:
                best_idx, best_score = idx, score
        if best_idx is not None and best_score >= LABEL_MATCH_THRESHOLD:
            used_b.add(best_idx)
            rb = rows_b[best_idx]
            results.append({
                "label": ra["label"], "document_value": ra["value"][:40], "reference_value": rb["value"][:40],
                "status": "match" if _values_equal(ra["value"], rb["value"]) else "differs",
            })
        else:
            results.append({"label": ra["label"], "document_value": ra["value"][:40],
                            "reference_value": None, "status": "only_in_document"})
    for idx, rb in enumerate(rows_b):
        if idx not in used_b:
            results.append({"label": rb["label"], "document_value": None,
                            "reference_value": rb["value"][:40], "status": "only_in_reference"})
    return results


class ReferenceCompareCheck(BaseCheck):
    """Compares document against a user-supplied genuine reference document (R4, C1)."""

    id = "reference_compare"
    name = "Reference Document Comparison"
    category = "reference"
    weight = 1.5
    applies_to = ["*"]
    priority = 90

    def _record(self, context: dict[str, Any], **kwargs: Any) -> ReferenceComparison:
        comparison = ReferenceComparison(**kwargs)
        context["reference_comparison"] = comparison
        return comparison

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        from app.core.enrichment import enrich_bundle
        enrich_bundle(bundle)
        ref: DocumentBundle | None = context.get("reference_bundle")
        if ref is not None:
            enrich_bundle(ref)

        if ref is None:
            self._record(context, performed=False, status="not_supplied",
                         summary="No reference document was supplied; reference comparison was not performed.")
            return [self.create_finding(
                "no_reference", "Reference Comparison: Not Performed (No Reference Supplied)", Severity.INFO,
                "No genuine reference document was supplied, so no comparison against a known-genuine sample "
                "was performed.", metadata={"not_performed": True})]

        if bundle.sha256 == ref.sha256:
            self._record(context, performed=False, status="identical_file", independent_reference=False,
                         summary="The reference is byte-for-byte the same file as the uploaded document.")
            return [self.create_finding(
                "identical_reference", "Identical File Used As Reference - Not An Independent Reference", Severity.INFO,
                "The supplied reference file is identical (same SHA-256) to the uploaded document. A document "
                "compared with itself proves nothing, so the comparison was not performed and the trust level "
                "is NOT raised. Supply a separate, known-genuine reference.",
                metadata={"not_performed": True, "sha256": bundle.sha256})]

        doc_text, ref_text = bundle.full_text, ref.full_text
        if len(ref_text.strip()) < MIN_TEXT_CHARS or len(doc_text.strip()) < MIN_TEXT_CHARS:
            who = "reference" if len(ref_text.strip()) < MIN_TEXT_CHARS else "uploaded document"
            self._record(context, performed=False, status="unreadable",
                         summary=f"The {who} has no readable text; comparison could not be performed.")
            return [self.create_finding(
                "reference_unreadable", "Reference Comparison: Not Performed (Unreadable Content)", Severity.INFO,
                f"The {who} contains no readable text (OCR unavailable, failed or empty), so a field-by-field "
                "comparison could not be performed.", metadata={"unverifiable": True, "not_performed": True})]

        dtype = bundle.metadata.get("doc_type", "unknown")
        rtype = ref.metadata.get("doc_type", "unknown")
        rows_d, rows_r = bundle.metadata.get("label_values", []), ref.metadata.get("label_values", [])
        text_sim = fuzz.ratio(re.sub(r"\s+", " ", doc_text.lower()), re.sub(r"\s+", " ", ref_text.lower()))
        layout_sim = label_structure_similarity(rows_d, rows_r)
        vis_sim = visual_similarity(bundle, ref)
        common = dict(document_type=dtype, reference_type=rtype, text_similarity=round(text_sim, 1),
                      layout_similarity=None if layout_sim is None else round(layout_sim, 1),
                      visual_similarity=None if vis_sim is None else round(vis_sim, 1))

        # ---- document type check
        types_known = dtype != "unknown" and rtype != "unknown"
        if types_known and dtype != rtype and (layout_sim is None or layout_sim < LAYOUT_SAME_TEMPLATE):
            self._record(context, performed=True, status="type_mismatch", independent_reference=True,
                         summary=f"Uploaded document looks like a {dtype}; the reference looks like a {rtype}.",
                         **common)
            return [self.create_finding(
                "ref_type_mismatch", "Reference Is A Different Document Type", Severity.MEDIUM,
                f"The uploaded document appears to be a '{dtype.replace('_', ' ')}' but the supplied reference "
                f"appears to be a '{rtype.replace('_', ' ')}'. A reference of a different type cannot support "
                f"authenticity (text similarity {text_sim:.0f}%"
                + (f", layout similarity {layout_sim:.0f}%" if layout_sim is not None else "")
                + "). Supply a genuine reference of the same document type.",
                metadata={"document_type": dtype, "reference_type": rtype, "text_similarity": round(text_sim, 1)})]

        findings: list[Finding] = []
        if bundle.page_count != ref.page_count:
            findings.append(self.create_finding(
                "ref_page_mismatch", "Page Count Differs From Reference", Severity.MEDIUM,
                f"Uploaded document has {bundle.page_count} page(s); the reference has {ref.page_count}.",
                metadata={"doc_pages": bundle.page_count, "ref_pages": ref.page_count}))

        # ---- critical (categorised) fields
        fields_d, fields_r = bundle.metadata.get("extracted_fields", {}), ref.metadata.get("extracted_fields", {})
        critical_conflicts, date_conflicts = [], []
        for key in CRITICAL_FIELDS + DATE_FIELDS:
            dv, rv = fields_d.get(key), fields_r.get(key)
            if dv and rv and not any(_values_equal(d, r) for d in dv for r in rv):
                (critical_conflicts if key in CRITICAL_FIELDS else date_conflicts).append(
                    f"{key.replace('_', ' ')} (document: {dv[0][:30]} / reference: {rv[0][:30]})")

        # ---- generic field-by-field comparison
        comparisons = compare_fields(rows_d, rows_r)
        matches = sum(1 for c in comparisons if c["status"] == "match")
        differs = [c for c in comparisons if c["status"] == "differs"]
        comparable = matches + len(differs)
        match_ratio = (matches / comparable) if comparable else None
        common.update(field_match_ratio=None if match_ratio is None else round(match_ratio, 2),
                      field_comparisons=comparisons[:60])

        if critical_conflicts:
            findings.append(self.create_finding(
                "ref_field_mismatch", "Critical Field Conflict With Reference", Severity.HIGH,
                "Critical fields differ from the reference: " + "; ".join(critical_conflicts) + "." + _ASSUMPTION,
                metadata={"mismatches": critical_conflicts, "evidence_strength": 75}))
        if date_conflicts:
            findings.append(self.create_finding(
                "ref_date_mismatch", "Date Fields Differ From Reference", Severity.MEDIUM,
                "Date fields differ from the reference: " + "; ".join(date_conflicts) + "." + _ASSUMPTION,
                metadata={"mismatches": date_conflicts}))
        other = [c for c in differs if not any(c["label"] in m.lower() for m in critical_conflicts + date_conflicts)]
        if other and not critical_conflicts:
            sample = "; ".join(f"{c['label']} ('{c['document_value']}' vs '{c['reference_value']}')" for c in other[:6])
            findings.append(self.create_finding(
                "ref_values_differ", f"{len(other)} Field Value(s) Differ From Reference", Severity.MEDIUM,
                f"Field-by-field comparison found differing values: {sample}." + _ASSUMPTION,
                metadata={"differing_fields": len(other)}))

        if layout_sim is not None and layout_sim < LAYOUT_DIFFERENT:
            findings.append(self.create_finding(
                "ref_layout_differs", "Layout Differs From Reference", Severity.MEDIUM,
                f"Field/label structure similarity to the reference is only {layout_sim:.0f}% although both look "
                f"like a '{dtype.replace('_', ' ')}'. The document may use a different template.",
                metadata={"layout_similarity": round(layout_sim, 1)}))

        has_conflict = bool(critical_conflicts or date_conflicts or other)
        layout_ok = layout_sim is not None and layout_sim >= LAYOUT_SAME_TEMPLATE
        enough = matches >= MIN_COMPARABLE_FIELDS and match_ratio is not None and match_ratio >= 0.8
        summary_bits = f"text {text_sim:.0f}%" + (f", layout {layout_sim:.0f}%" if layout_sim is not None else "") + \
            (f", visual {vis_sim:.0f}%" if vis_sim is not None else "") + \
            (f", fields matched {matches}/{comparable}" if comparable else "")

        if not has_conflict and layout_ok and enough:
            context["reference_matched"] = True
            context["user_reference_matched"] = True
            self._record(context, performed=True, status="compared_match", independent_reference=True,
                         summary=f"Matches the supplied reference ({summary_bits}) (reference not independently verified).", **common)
            findings.append(self.create_finding(
                "ref_match_verified", "Matches Supplied Reference (Reference Not Independently Verified)", Severity.INFO,
                f"Same document type ({dtype.replace('_', ' ')}); layout and fields are consistent with the "
                f"supplied reference ({summary_bits}). Note: matches the reference you supplied, but the reference itself was not independently verified.",
                metadata={"text_similarity": round(text_sim, 1), "layout_similarity": round(layout_sim, 1),
                          "trust_l3_achieved": True, "evaluated": True}))
        elif has_conflict:
            self._record(context, performed=True, status="compared_differences", independent_reference=True,
                         summary=f"Differences found against the reference ({summary_bits}).", **common)
        else:
            self._record(context, performed=True, status="compared_inconclusive", independent_reference=True,
                         summary=f"No conflicts, but too little comparable structure to confirm ({summary_bits}).",
                         **common)
            findings.append(self.create_finding(
                "ref_inconclusive", "Reference Comparison Inconclusive", Severity.INFO,
                f"No conflicting values were found ({summary_bits}) but there were not enough matching, comparable "
                f"fields (need {MIN_COMPARABLE_FIELDS}+ with 80% agreement and a matching layout) to treat this as "
                "a confirmed match. The trust level is not raised.",
                metadata={"text_similarity": round(text_sim, 1)}))
        return findings
