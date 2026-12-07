"""File metadata forensic analysis check (P2)."""
import io
import re
from datetime import datetime
from typing import Any

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity

# Known casual online editing / manipulation tools
SUSPICIOUS_PRODUCERS = [
    "sejda",
    "ilovepdf",
    "pdfescape",
    "smallpdf",
    "canva",
    "pdf2go",
    "sodapdf",
]


def parse_pdf_date(date_str: str | None) -> datetime | None:
    """Parse PDF date format (e.g., D:YYYYMMDDHHmmSS or ISO string)."""
    if not date_str:
        return None

    clean = date_str.replace("'", "")
    # Check for D:YYYYMMDDHHMMSS format
    m = re.match(r"D:(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?", clean)
    if m:
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        hour = int(m.group(4) or 0)
        minute = int(m.group(5) or 0)
        second = int(m.group(6) or 0)
        try:
            return datetime(year, month, day, hour, minute, second)
        except ValueError:
            return None

    # Try ISO formats
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(clean[:19], fmt)
        except ValueError:
            pass
    return None


class FileMetadataCheck(BaseCheck):
    """Forensic check for document metadata anomalies and editing signatures."""

    id = "file_meta"
    name = "Metadata Forensics"
    category = "integrity"
    weight = 1.0
    applies_to = [".pdf", ".docx", ".png", ".jpg", ".jpeg"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []

        if bundle.extension == ".pdf":
            self._check_pdf_metadata(bundle, findings)
        elif bundle.extension == ".docx":
            self._check_docx_metadata(bundle, findings)
        elif bundle.extension in (".png", ".jpg", ".jpeg"):
            self._check_image_metadata(bundle, findings)

        return findings

    def _check_pdf_metadata(self, bundle: DocumentBundle, findings: list[Finding]) -> None:
        try:
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(bundle.raw_bytes))
            meta = reader.metadata or {}

            producer = str(meta.get("/Producer", "")).lower()
            creator = str(meta.get("/Creator", "")).lower()
            author = str(meta.get("/Author", ""))
            creation_date_raw = meta.get("/CreationDate")
            mod_date_raw = meta.get("/ModDate")

            bundle.metadata["pdf_meta"] = {
                "producer": producer,
                "creator": creator,
                "author": author,
                "creation_date": str(creation_date_raw),
                "mod_date": str(mod_date_raw),
            }

            # 1. Suspicious web/online editor signature
            for tool in SUSPICIOUS_PRODUCERS:
                if tool in producer or tool in creator:
                    findings.append(
                        self.create_finding(
                            "suspicious_producer",
                            "Online Document Editor Detected",
                            Severity.MEDIUM,
                            f"Metadata contains signature of web modification utility '{tool}'. "
                            f"Producer: {producer or 'None'}, Creator: {creator or 'None'}.",
                        )
                    )
                    break

            # 2. Chronological date paradox (ModDate earlier than CreationDate)
            c_date = parse_pdf_date(creation_date_raw)
            m_date = parse_pdf_date(mod_date_raw)

            if c_date and m_date:
                if m_date < c_date:
                    findings.append(
                        self.create_finding(
                            "date_paradox",
                            "Impossible Modification Timestamp",
                            Severity.MEDIUM,
                            f"Modification timestamp ({m_date}) precedes creation timestamp ({c_date}). "
                            "This indicates manual tampering or timestamp spoofing.",
                        )
                    )
            # 3. PDF trailer /ID divergence - INFORMATIONAL ONLY.
            # Decision: QPDF, Ghostscript, pdftk and Acrobat all regenerate ID[1] on an ordinary save, so a
            # differing pair describes a large share of legitimate PDFs. It is reported for transparency but never
            # raises risk by itself (verified in the Phase 2 false-positive audit).
            try:
                import pikepdf
                with pikepdf.Pdf.open(io.BytesIO(bundle.raw_bytes)) as pdf:
                    trailer = pdf.trailer
                    if "/ID" in trailer and len(trailer["/ID"]) >= 2:
                        id_orig = bytes(trailer["/ID"][0])
                        id_mod = bytes(trailer["/ID"][1])
                        if id_orig != id_mod:
                            findings.append(
                                self.create_finding(
                                    "pdf_trailer_id_mismatch",
                                    "PDF Was Re-saved After First Creation (Informational)",
                                    Severity.INFO,
                                    "The PDF trailer's two file identifiers differ, which means the file was written "
                                    "again after it was first created. This is normal for many legitimate tools and "
                                    "is NOT evidence of tampering by itself.",
                                    metadata={"id_orig": id_orig.hex(), "id_mod": id_mod.hex()},
                                )
                            )
            except Exception:
                pass
        except Exception as exc:
            findings.append(
                self.create_finding(
                    "meta_parse_error",
                    "Metadata Inaccessible",
                    Severity.INFO,
                    f"Document metadata could not be fully parsed: {exc}",
                )
            )

    def _check_docx_metadata(self, bundle: DocumentBundle, findings: list[Finding]) -> None:
        props = bundle.metadata.get("docx_properties", {})
        creator = props.get("author") or ""
        last_modified_by = props.get("last_modified_by") or ""

        if creator and last_modified_by and creator != last_modified_by:
            findings.append(
                self.create_finding(
                    "docx_author_discrepancy",
                    "Multiple Document Authors/Editors",
                    Severity.INFO,
                    f"Document authored by '{creator}' but last edited by '{last_modified_by}'.",
                )
            )

    def _check_image_metadata(self, bundle: DocumentBundle, findings: list[Finding]) -> None:
        exif = bundle.metadata.get("exif", {})
        if not exif:
            findings.append(
                self.create_finding(
                    "no_exif",
                    "Missing EXIF Metadata",
                    Severity.INFO,
                    "Image contains no camera/sensor EXIF metadata (typical for digital exports, screenshots, or sanitized files).",
                )
            )
        else:
            software = exif.get("305", "")  # Tag 305 = Software
            if any(s in software.lower() for s in ["photoshop", "gimp", "canva", "picsart"]):
                findings.append(
                    self.create_finding(
                        "image_editing_software",
                        "Photo Editing Software Detected",
                        Severity.MEDIUM,
                        f"Image EXIF metadata indicates processing with editing software '{software}'.",
                    )
                )
