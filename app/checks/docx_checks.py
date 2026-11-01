"""Word (.docx) structural and revision forensics check (P2)."""
import io
import re
import zipfile
from typing import Any

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class DocxRevisionCheck(BaseCheck):
    """Forensic check inspecting DOCX track changes, unaccepted revisions, and embedded metadata."""

    id = "docx_revisions"
    name = "DOCX Revision Forensics"
    category = "integrity"
    weight = 1.0
    applies_to = [".docx"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []

        try:
            with zipfile.ZipFile(io.BytesIO(bundle.raw_bytes)) as zf:
                if "word/document.xml" not in zf.namelist():
                    findings.append(
                        self.create_finding(
                            "missing_word_document",
                            "Malformed DOCX Archive",
                            Severity.HIGH,
                            "DOCX archive does not contain 'word/document.xml'.",
                        )
                    )
                    return findings

                doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")

                # 1. Check for unaccepted track changes insertions (<w:ins>)
                insertions = re.findall(r"<w:ins\b[^>]*>(.*?)</w:ins>", doc_xml, re.DOTALL)
                deletions = re.findall(r"<w:del\b[^>]*>(.*?)</w:del>", doc_xml, re.DOTALL)

                if insertions or deletions:
                    clean_ins = len(insertions)
                    clean_del = len(deletions)
                    findings.append(
                        self.create_finding(
                            "unaccepted_track_changes",
                            "Unaccepted Track Changes Detected",
                            Severity.MEDIUM,
                            f"Document contains {clean_ins} pending insertions and {clean_del} pending deletions. "
                            "Content has unfinalized or hidden modifications.",
                            metadata={"insertions_count": clean_ins, "deletions_count": clean_del}
                        )
                    )

                # 2. Check for comments
                if "word/comments.xml" in zf.namelist():
                    findings.append(
                        self.create_finding(
                            "embedded_comments",
                            "Document Contains Editorial Comments",
                            Severity.INFO,
                            "Editorial comments were left embedded in the DOCX package.",
                        )
                    )

        except Exception as exc:
            findings.append(
                self.create_finding(
                    "docx_inspect_error",
                    "DOCX Forensics Error",
                    Severity.INFO,
                    f"Could not complete DOCX XML stream inspection: {exc}",
                )
            )

        return findings
