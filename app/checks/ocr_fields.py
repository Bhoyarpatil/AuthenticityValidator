"""OCR status and field-extraction reporting (P3, C8).

The actual OCR / extraction runs in `app.core.enrichment.enrich_bundle` before any check executes; this check turns
the outcome into evidence-bearing findings and tells the scorer what could and could not be read.
"""
from typing import Any

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity

LOW_OCR_CONFIDENCE = 60.0


class MultilingualOcrFieldCheck(BaseCheck):
    """Reports OCR (English, Hindi, Marathi) and field extraction results."""

    id = "ocr_fields"
    name = "Multilingual OCR & Field Extraction"
    category = "semantic"
    weight = 1.0
    applies_to = ["*"]
    priority = 10

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        ocr = bundle.metadata.get("ocr", {"status": "not_needed"})
        status = ocr.get("status")
        text_len = len(bundle.full_text.strip())

        if status == "unavailable":
            findings.append(self.create_finding(
                "tesseract_missing", "OCR Engine Unavailable for Scanned Content", Severity.INFO,
                "Tesseract OCR is not installed or detected. Text on scanned/image pages could NOT be read, so "
                "text-based checks were NOT performed. Install Tesseract with eng+hin+mar language data.",
                metadata={"unverifiable": True, "not_performed": True},
            ))
            context["ocr_unverifiable"] = True
        elif status == "failed":
            findings.append(self.create_finding(
                "ocr_failed", "OCR Failed", Severity.INFO,
                f"OCR could not read the scanned content ({', '.join(ocr.get('errors', [])) or 'unknown error'}). "
                "Text-based checks were NOT performed.",
                metadata={"unverifiable": True, "not_performed": True},
            ))
            context["ocr_unverifiable"] = True
        elif status in ("performed", "partial"):
            conf = ocr.get("mean_confidence")
            partial = status == "partial"
            msg = (f"OCR ({ocr.get('language')}) read {ocr.get('pages')} of {ocr.get('pages_needing_ocr')} "
                   f"scanned page(s); mean word confidence {conf:.0f}%." if conf is not None
                   else f"OCR ({ocr.get('language')}) completed.")
            if partial:
                msg += " Some pages were not OCR-processed."
            low = conf is not None and conf < LOW_OCR_CONFIDENCE
            if low:
                msg += " Confidence is LOW: extracted digits and dates may be misread, so numeric findings are downgraded."
            findings.append(self.create_finding(
                "ocr_performed", "OCR Performed" + (" (Low Confidence)" if low else ""), Severity.INFO, msg,
                metadata={"mean_confidence": conf, "language": ocr.get("language"), "low_confidence": low},
            ))

        if text_len < 30:
            context["no_readable_text"] = True
            if status not in ("unavailable", "failed"):
                findings.append(self.create_finding(
                    "no_text", "No Readable Text Found", Severity.INFO,
                    "No usable text could be extracted from this document, so content checks "
                    "(fields, dates, identifiers, reference comparison) were NOT performed.",
                    metadata={"unverifiable": True, "not_performed": True},
                ))
            return findings

        fields: dict[str, list[str]] = bundle.metadata.get("extracted_fields", {})
        context["extracted_fields"] = fields
        context["fields_count"] = len(fields)
        if fields:
            findings.append(self.create_finding(
                "fields_extracted", "Document Fields Extracted", Severity.INFO,
                f"Parsed document fields: {', '.join(sorted(fields))}. Detected document type: "
                f"{bundle.metadata.get('doc_type', 'unknown')}.",
                metadata={"fields_count": sum(len(v) for v in fields.values()),
                          "doc_type": bundle.metadata.get("doc_type", "unknown"), "evaluated": True},
            ))
        else:
            findings.append(self.create_finding(
                "no_fields", "No Structured Fields Recognised", Severity.INFO,
                "Text was readable but no labelled fields (name, dates, ID numbers, totals) were recognised, "
                f"so field-based consistency could not be evaluated. Document type: "
                f"{bundle.metadata.get('doc_type', 'unknown')}.",
            ))
        return findings
