"""Multilingual OCR and field extraction engine (English, Hindi, Marathi) (P3, C8)."""
import re
from typing import Any

from app.api.health import check_tesseract
from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity

# Multilingual field extraction keywords (English, Hindi, Marathi)
FIELD_KEYWORDS = {
    "date": [
        "date", "dated", "issue date", "expiry date", "valid upto",
        "दिनांक", "तारीख", "जारी दिनांक", "जन्म तारीख", "जन्म तिथि"
    ],
    "name": [
        "name", "student name", "candidate name", "holder",
        "नाव", "नाम", "विद्यार्थ्याचे नाव", "अभ्यर्थी का नाम"
    ],
    "id_number": [
        "id no", "reg no", "roll no", "aadhaar", "pan", "gstin",
        "क्रमांक", "नोंदणी क्रमांक", "अनुक्रमांक", "आधार", "पॅन"
    ],
    "certificate": [
        "certificate", "mark sheet", "degree", "diploma",
        "प्रमाणपत्र", "पदवी", "गुणपत्रिका"
    ]
}


class MultilingualOcrFieldCheck(BaseCheck):
    """Executes OCR across English, Hindi, and Marathi when Tesseract is available (C8)."""

    id = "ocr_fields"
    name = "Multilingual OCR & Field Extraction"
    category = "semantic"
    weight = 1.0
    applies_to = [".pdf", ".png", ".jpg", ".jpeg"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        tess_avail, tess_langs = check_tesseract()

        # Build available language list prioritizing eng, hin, mar
        langs_to_use = [lang for lang in ["eng", "hin", "mar"] if lang in tess_langs] or ["eng"]
        lang_str = "+".join(langs_to_use)

        if not tess_avail:
            # If document already has native digital text (e.g. digital PDF), OCR is optional
            has_digital_text = any(len(p.text.strip()) > 20 for p in bundle.pages)
            if not has_digital_text:
                findings.append(
                    self.create_finding(
                        "tesseract_missing",
                        "OCR Engine Unavailable for Scanned Content",
                        Severity.INFO,
                        "Tesseract OCR is not installed or detected on host. Scanned image field extraction "
                        "is UNVERIFIABLE. Install Tesseract with 'eng+hin+mar' language data to enable OCR.",
                        metadata={"unverifiable": True}
                    )
                )
                context["ocr_unverifiable"] = True
            return findings

        # Run OCR with pytesseract
        try:
            import pytesseract
            for page in bundle.pages:
                if page.image is not None and not page.ocr_text:
                    try:
                        ocr_result = pytesseract.image_to_string(page.image, lang=lang_str)
                        page.ocr_text = ocr_result.strip()
                    except Exception:
                        page.ocr_text = ""
        except ImportError:
            findings.append(
                self.create_finding(
                    "pytesseract_missing",
                    "pytesseract Library Unavailable",
                    Severity.INFO,
                    "pytesseract python library is not loaded.",
                )
            )

        # Field extraction from combined text (native digital + OCR)
        full_text = bundle.full_text
        extracted_fields: dict[str, list[str]] = {}

        for category, keywords in FIELD_KEYWORDS.items():
            matches = []
            for kw in keywords:
                # Find line containing keyword
                pattern = rf"(?i)(?:{re.escape(kw)})[\s:]+([^\n\r]+)"
                found = re.findall(pattern, full_text)
                for item in found:
                    clean = item.strip()[:60]
                    if clean and clean not in matches:
                        matches.append(clean)
            if matches:
                extracted_fields[category] = matches

        bundle.metadata["extracted_fields"] = extracted_fields
        context["extracted_fields"] = extracted_fields

        if extracted_fields:
            findings.append(
                self.create_finding(
                    "fields_extracted",
                    "Document Fields Extracted",
                    Severity.INFO,
                    f"Successfully parsed multilingual document fields: {', '.join(extracted_fields.keys())}.",
                    metadata={"fields_count": sum(len(v) for v in extracted_fields.values())}
                )
            )

        return findings
