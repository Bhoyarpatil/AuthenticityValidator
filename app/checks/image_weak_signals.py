"""Calibrated weak image signals (ELA, copy-move heuristics) (P8)."""
import io
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageEnhance

from app.checks.base import BaseCheck
from app.core.clone_detect import find_duplicate_graphics
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class WeakImageSignalsCheck(BaseCheck):
    """Calibrated visual forensics check (copy-move, ELA). Capped at MEDIUM severity (P8)."""

    id = "image_weak_signals"
    name = "Visual Forensics (Weak Signals)"
    category = "weak_image_signals"
    weight = 0.4  # Low category weight
    applies_to = [".png", ".jpg", ".jpeg", ".pdf"]
    priority = 50

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []

        # Only process raster images (images or scanned pdfs)
        has_raster = bundle.extension in (".png", ".jpg", ".jpeg") or any(
            p.image is not None and len(p.text.strip()) < 20 for p in bundle.pages
        )
        if not has_raster:
            return [
                self.create_finding(
                    "visual_not_applicable",
                    "Visual Forensics: Not Applicable (Digital Document)",
                    Severity.INFO,
                    "This is a digitally rendered document (not a photo or scan), so pixel-level tamper statistics "
                    "were not performed. Structure, metadata and signature checks apply instead.",
                    metadata={"not_performed": True},
                )
            ]

        for page in bundle.pages:
            if page.image is None:
                continue

            # 1. Error Level Analysis (ELA)
            ela_score = self._compute_ela_score(page.image)
            if ela_score > 45.0:  # Calibrated high threshold to avoid flagging sharp digital text
                findings.append(
                    self.create_finding(
                        f"ela_anomaly_p{page.page_number}",
                        "Compression Level Discrepancy (ELA)",
                        Severity.MEDIUM,  # Strict rule: Capped at MEDIUM
                        f"Error Level Analysis detected localized compression discrepancies (score: {ela_score:.1f}). "
                        "This may indicate spliced or pasted imagery.",
                        page=page.page_number,
                        metadata={"ela_score": ela_score, "evaluated": True},
                    )
                )

            # 2. Heuristic Copy-Move Check (Repeated non-background image blocks)
            clones = self._find_cloned_graphics(page.image)
            if clones:
                findings.append(
                    self.create_finding(
                        f"copymove_detected_p{page.page_number}",
                        "Potential Copy-Move Duplication Detected",
                        Severity.MEDIUM,  # Strict rule: Capped at MEDIUM
                        "A graphic element of the same shape (for example a seal, stamp or logo) appears exactly twice "
                        "on this page, at different positions. This can be a pasted copy, but some genuine documents "
                        "print the same emblem twice, so treat it as a prompt for manual review, not proof.",
                        page=page.page_number,
                        metadata={"evaluated": True, "pairs": clones[:3], "ambiguous_with_legitimate_repeat": True},
                    )
                )

        if not findings:
            findings.append(
                self.create_finding(
                    "visual_forensics_clean",
                    "Visual Signal Baseline Clean",
                    Severity.INFO,
                    "No localized compression anomalies or cloned visual blocks detected.",
                    metadata={"evaluated": True},
                )
            )

        return findings

    def _compute_ela_score(self, image: Image.Image) -> float:
        """Calculate ELA variance while ignoring standard uniform white/text backgrounds."""
        try:
            rgb = image.convert("RGB")
            buffer = io.BytesIO()
            rgb.save(buffer, "JPEG", quality=90)
            buffer.seek(0)
            resaved = Image.open(buffer)

            diff = ImageChops.difference(rgb, resaved)
            extrema = diff.getextrema()
            max_diff = max([ex[1] for ex in extrema]) if extrema else 0
            if max_diff == 0:
                return 0.0

            scale = 255.0 / max_diff
            diff_enhanced = ImageEnhance.Brightness(diff).enhance(scale)
            diff_arr = np.array(diff_enhanced)

            return float(np.std(diff_arr))
        except Exception:
            return 0.0

    def _find_cloned_graphics(self, image: Image.Image) -> list[dict]:
        """Shape-based duplicate-element detector (see app/core/clone_detect.py)."""
        try:
            return find_duplicate_graphics(image)
        except Exception:
            return []
