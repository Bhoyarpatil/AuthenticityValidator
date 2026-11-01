"""PDF low-level structural integrity check (P2)."""
import io
import re
from typing import Any

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class PdfStructureCheck(BaseCheck):
    """Forensic check analyzing PDF object structures, embedded scripts, and font anomalies."""

    id = "pdf_structure"
    name = "PDF Structure Analysis"
    category = "structure"
    weight = 1.0
    applies_to = [".pdf"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        raw = bundle.raw_bytes

        # 1. Check for Embedded JavaScript
        if re.search(rb"/Type\s*/Action\s*/S\s*/JavaScript|/JS\b", raw):
            findings.append(
                self.create_finding(
                    "embedded_javascript",
                    "Embedded Executable JavaScript Detected",
                    Severity.HIGH,
                    "PDF file contains embedded JavaScript actions, which may execute code or alter dynamic form contents.",
                )
            )

        # 2. Check for Embedded Files / Attachments
        if rb"/EmbeddedFiles" in raw:
            findings.append(
                self.create_finding(
                    "embedded_files",
                    "Embedded File Attachments Present",
                    Severity.INFO,
                    "PDF contains embedded file streams (/EmbeddedFiles).",
                )
            )

        # 3. Analyze EOF markers and incremental update trailers
        eof_count = len(re.findall(rb"%%EOF", raw))
        if eof_count > 1:
            findings.append(
                self.create_finding(
                    "multiple_eof_markers",
                    "Incremental Updates Present",
                    Severity.INFO,
                    f"PDF contains {eof_count} distinct revision segments (%%EOF markers).",
                    metadata={"revision_count": eof_count}
                )
            )
        elif eof_count == 0:
            findings.append(
                self.create_finding(
                    "missing_eof",
                    "Truncated or Malformed PDF",
                    Severity.HIGH,
                    "PDF is missing the standard %%EOF termination marker.",
                )
            )

        # 4. Check for multiple startxref offsets
        startxref_matches = list(re.finditer(rb"startxref\s+(\d+)", raw))
        if len(startxref_matches) > 1 and eof_count <= 1:
            findings.append(
                self.create_finding(
                    "orphaned_xref",
                    "Anomalous Cross-Reference Pointers",
                    Severity.MEDIUM,
                    "Multiple startxref pointers detected without matching EOF revisions.",
                )
            )

        # 5. Font Analysis using pypdf
        try:
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(raw))
            fonts_found = set()
            for page in reader.pages:
                if "/Resources" in page and "/Font" in page["/Resources"]:
                    font_dict = page["/Resources"]["/Font"]
                    for font_key in font_dict:
                        font_obj = font_dict[font_key]
                        if hasattr(font_obj, "get") and font_obj.get("/BaseFont"):
                            fonts_found.add(str(font_obj.get("/BaseFont")))

            bundle.metadata["fonts"] = list(fonts_found)
            # Check for excessive mixing of unrelated fonts in a single short document
            if len(bundle.pages) <= 2 and len(fonts_found) >= 6:
                findings.append(
                    self.create_finding(
                        "font_mixing",
                        "High Font Variability Detected",
                        Severity.MEDIUM,
                        f"Short document uses {len(fonts_found)} different fonts ({', '.join(list(fonts_found)[:5])}...), which may suggest text insertions.",
                    )
                )
        except Exception:
            pass

        return findings
