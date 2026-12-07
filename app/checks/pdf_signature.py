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
    priority = 20

    @staticmethod
    def _validation_context():
        """Build a pyHanko validation context from TRUSTED_CA_CERT_DIR (PEM/DER files), or None."""
        from pathlib import Path

        from app.config import settings
        if not settings.TRUSTED_CA_CERT_DIR:
            return None
        folder = Path(settings.TRUSTED_CA_CERT_DIR)
        if not folder.is_dir():
            return None
        try:
            from pyhanko.keys import load_cert_from_pemder
            from pyhanko_certvalidator import ValidationContext
            roots = [load_cert_from_pemder(str(p)) for p in folder.iterdir()
                     if p.suffix.lower() in (".pem", ".crt", ".cer", ".der")]
            return ValidationContext(trust_roots=roots) if roots else None
        except Exception:
            return None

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
            vc = self._validation_context()
            for sig in sig_fields:
                try:
                    status = validate_pdf_signature(sig, signer_validation_context=vc) if vc else \
                        validate_pdf_signature(sig)
                    signer_name = status.signing_cert.subject.human_friendly if status.signing_cert else "Unknown"

                    if not status.intact or not status.valid:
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
                    elif status.trusted:
                        valid_count += 1
                        findings.append(
                            self.create_finding(
                                "valid_signature",
                                "Cryptographically Valid Digital Signature",
                                Severity.INFO,
                                f"Digital signature by '{signer_name}' is valid, intact and chains to a configured "
                                "trusted root. The document is unchanged since signing.",
                                metadata={"signer": signer_name, "intact": True, "trusted": True,
                                          "trust_l2_achieved": True}
                            )
                        )
                    else:
                        findings.append(
                            self.create_finding(
                                "signature_untrusted",
                                "Signature Intact, Signer Not Trusted",
                                Severity.INFO,
                                f"The signature by '{signer_name}' is mathematically intact (document unchanged "
                                "since signing) but the signer's certificate does NOT chain to a trusted root "
                                "(none configured or chain unknown). Anyone can create such a signature, so it "
                                "does not raise the trust level. Set TRUSTED_CA_CERT_DIR to trust specific issuers.",
                                metadata={"signer": signer_name, "intact": True, "trusted": False,
                                          "not_performed": True}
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
