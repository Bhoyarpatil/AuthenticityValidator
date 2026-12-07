"""QR code and Barcode detection and Verification-URL analysis (P3, C1)."""
from typing import Any
from urllib.parse import urlparse

import numpy as np

from app.checks.base import BaseCheck
from app.config import settings
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class QrBarcodeCheck(BaseCheck):
    """Detects and decodes QR codes and analyzes verification URLs (P3, C1)."""

    id = "qr_barcode"
    name = "QR & Barcode Verification"
    category = "cryptographic"
    weight = 1.2
    applies_to = [".pdf", ".png", ".jpg", ".jpeg"]
    priority = 60

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []

        try:
            import cv2
            detector = cv2.QRCodeDetector()

            qr_count = 0
            for page in bundle.pages:
                if page.image is None:
                    continue

                # Convert PIL image to cv2 BGR numpy array
                img_array = np.array(page.image)
                if len(img_array.shape) == 3 and img_array.shape[2] == 3:
                    cv_img = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR)
                else:
                    cv_img = img_array

                # Detect and decode QR
                val, points, _ = detector.detectAndDecode(cv_img)
                if val:
                    qr_count += 1
                    clean_val = val.strip()

                    # Analyze if payload is a verification URL
                    parsed = urlparse(clean_val)
                    if parsed.scheme in ("http", "https") and parsed.netloc:
                        domain = parsed.netloc
                        findings.append(
                            self.create_finding(
                                f"qr_url_p{page.page_number}",
                                "Verification URL Detected in QR",
                                Severity.INFO,
                                f"QR code encodes verification URL: {parsed.scheme}://{domain}{parsed.path[:30]}... "
                                "The QR content was NOT verified with the issuer (issuer verification not performed); "
                                "a QR code's presence does not raise the trust level.",
                                page=page.page_number,
                                metadata={"url": clean_val, "domain": domain, "not_performed": True}
                            )
                        )
                        # Mark QR present (informational only: never grants a trust level by itself)
                        context["qr_verification_url"] = clean_val
                        context["qr_present"] = True
                    else:
                        findings.append(
                            self.create_finding(
                                f"qr_payload_p{page.page_number}",
                                "Embedded QR Data Decoded",
                                Severity.INFO,
                                f"QR code contains raw payload: {clean_val[:60]}... The payload cannot be "
                                "cryptographically verified, so it does not raise the trust level.",
                                page=page.page_number,
                                metadata={"payload": clean_val}
                            )
                        )
                        context["qr_present"] = True

            if qr_count == 0:
                findings.append(
                    self.create_finding(
                        "no_qr",
                        "No QR Code Detected",
                        Severity.INFO,
                        "Document does not contain machine-readable QR verification codes.",
                    )
                )

        except ImportError:
            findings.append(
                self.create_finding(
                    "opencv_missing",
                    "QR Detector Unavailable",
                    Severity.INFO,
                    "OpenCV library is not available for visual QR code scanning.",
                )
            )
        except Exception as exc:
            findings.append(
                self.create_finding(
                    "qr_scan_error",
                    "QR Code Inspection Error",
                    Severity.INFO,
                    f"An error occurred while scanning for QR codes: {exc}",
                )
            )

        return findings
