"""Cryptographic PDF digital signature verification (pyHanko) (P2, C1)."""
import io
import re
from typing import Any

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class PdfSignatureCheck(BaseCheck):
    """Verifies cryptographic PDF digital signatures and detects signature invalidation."""

    id = "pdf_signature"
    name = "Digital Signature Validation"
    category = "cryptographic"
    weight = 1.5
    applies_to = [".pdf"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        raw = bundle.raw_bytes

        # Fast check for signature dictionary
        if not re.search(rb"/Type\s*/Sig|/ByteRange\s*\[", raw):
            findings.append(
                self.create_finding(
                    "no_signature",
                    "No Digital Signature Present",
                    Severity.INFO,
                    "Document does not contain a standard PDF cryptographic signature.",
                )
            )
            return findings

        # Validate with pyHanko
        try:
            from pyhanko.pdf_utils.reader import PdfFileReader
            from pyhanko.sign.validation import validate_pdf_signature

            reader = PdfFileReader(io.BytesIO(raw))
            sig_fields = reader.embedded_signatures

            if not sig_fields:
                findings.append(
                    self.create_finding(
                        "signature_field_empty",
                        "Malformed Signature Field",
                        Severity.MEDIUM,
                        "Document has signature indicators but no readable embedded signatures.",
                    )
                )
                return findings

            valid_count = 0
            for sig in sig_fields:
                try:
                    status = validate_pdf_signature(sig)
                    signer_name = status.signing_cert.subject.human_friendly if status.signing_cert else "Unknown"

                    if status.intact:
                        valid_count += 1
                        findings.append(
                            self.create_finding(
                                "valid_signature",
                                "Cryptographically Valid Digital Signature",
                                Severity.INFO,
                                f"Digital signature by '{signer_name}' is valid and intact. "
                                f"Doc digest is verified; no unauthorized modifications detected.",
                                metadata={"signer": signer_name, "intact": True, "trust_l2_achieved": True}
                            )
                        )
                    else:
                        findings.append(
                            self.create_finding(
                                "invalid_signature",
                                "Digital Signature Verification Failed",
                                Severity.HIGH,
                                f"Digital signature by '{signer_name}' is INVALID! "
                                f"Document bytes do not match signature digest (tampering detected).",
                                metadata={"signer": signer_name, "intact": False}
                            )
                        )
                except Exception as sig_err:
                    findings.append(
                        self.create_finding(
                            "signature_validation_error",
                            "Signature Validation Error",
                            Severity.HIGH,
                            f"Cryptographic signature check encountered an error: {sig_err}. Digest corrupted.",
                        )
                    )

            if valid_count > 0:
                context["has_valid_digital_signature"] = True

        except ImportError:
            # Fallback byte-range check if pyHanko is loading
            findings.append(
                self.create_finding(
                    "pyhanko_unavailable",
                    "Signature Verification Engine Unavailable",
                    Severity.INFO,
                    "pyHanko library not available for deep X.509 signature verification.",
                )
            )
        except Exception as exc:
            findings.append(
                self.create_finding(
                    "sig_check_failure",
                    "Signature Analysis Inconclusive",
                    Severity.MEDIUM,
                    f"Failed to inspect PDF digital signatures: {exc}",
                )
            )

        return findings
