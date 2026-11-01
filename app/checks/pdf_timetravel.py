"""PDF Time-Travel incremental revision reconstruction and diff engine (C3)."""
import difflib
import io
import re
from typing import Any

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class PdfTimeTravelCheck(BaseCheck):
    """Parses and reconstructs incremental PDF revisions to identify modifications (C3)."""

    id = "pdf_timetravel"
    name = "PDF Time-Travel"
    category = "integrity"
    weight = 1.2
    applies_to = [".pdf"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        raw = bundle.raw_bytes

        # Find all %%EOF positions
        eof_matches = [m.end() for m in re.finditer(rb"%%EOF", raw)]
        if len(eof_matches) <= 1:
            # Single original revision
            findings.append(
                self.create_finding(
                    "single_revision",
                    "No Incremental Revisions",
                    Severity.INFO,
                    "Document contains a single atomic revision (no incremental updates).",
                )
            )
            return findings

        # Reconstruct revisions
        revisions_text: list[str] = []
        has_signature_at_rev: dict[int, bool] = {}

        try:
            import pypdf
            for idx, eof_pos in enumerate(eof_matches):
                rev_bytes = raw[:eof_pos]
                # Check for signature byte range in this revision
                has_sig = bool(re.search(rb"/ByteRange\s*\[", rev_bytes))
                has_signature_at_rev[idx + 1] = has_sig

                try:
                    reader = pypdf.PdfReader(io.BytesIO(rev_bytes), strict=False)
                    rev_text = " ".join((p.extract_text() or "").strip() for p in reader.pages)
                    revisions_text.append(rev_text)
                except Exception:
                    revisions_text.append("")

            # Compare revisions sequentially
            for i in range(len(revisions_text) - 1):
                prev_rev = i + 1
                next_rev = i + 2
                text_prev = revisions_text[i]
                text_next = revisions_text[i + 1]

                diff = list(difflib.ndiff(text_prev.split(), text_next.split()))
                added = [w[2:] for w in diff if w.startswith("+ ")]
                removed = [w[2:] for w in diff if w.startswith("- ")]

                if added or removed:
                    change_desc = (
                        f"Revision {next_rev} modified text from Revision {prev_rev}. "
                        f"Added words: {', '.join(added[:10]) or 'None'}. "
                        f"Removed words: {', '.join(removed[:10]) or 'None'}."
                    )

                    # CRITICAL: If previous revision had a digital signature, altering text is tampering!
                    if has_signature_at_rev.get(prev_rev, False):
                        findings.append(
                            self.create_finding(
                                f"tamper_post_signature_rev{next_rev}",
                                f"Post-Signature Tampering in Revision {next_rev}",
                                Severity.HIGH,
                                f"Document was cryptographically signed in Revision {prev_rev}, but Revision {next_rev} "
                                f"altered document contents! {change_desc}",
                                metadata={"added": added[:20], "removed": removed[:20]}
                            )
                        )
                    else:
                        findings.append(
                            self.create_finding(
                                f"incremental_edit_rev{next_rev}",
                                f"Incremental Text Modification in Revision {next_rev}",
                                Severity.MEDIUM,
                                f"Document text was altered in an incremental revision segment: {change_desc}",
                                metadata={"added": added[:20], "removed": removed[:20]}
                            )
                        )
                else:
                    findings.append(
                        self.create_finding(
                            f"clean_revision_rev{next_rev}",
                            f"Incremental Update (Non-Textual) in Revision {next_rev}",
                            Severity.INFO,
                            f"Revision {next_rev} updated metadata or annotations without modifying body text.",
                        )
                    )

        except Exception as exc:
            findings.append(
                self.create_finding(
                    "timetravel_parse_error",
                    "Revision Analysis Incomplete",
                    Severity.INFO,
                    f"Could not reconstruct all incremental revisions: {exc}",
                )
            )

        return findings
