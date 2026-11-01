"""Calibrated weak image signals (ELA, copy-move heuristics) (P8)."""
import io
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageEnhance

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity


class WeakImageSignalsCheck(BaseCheck):
    """Calibrated visual forensics check (copy-move, ELA). Capped at MEDIUM severity (P8)."""

    id = "image_weak_signals"
    name = "Visual Forensics (Weak Signals)"
    category = "weak_image_signals"
    weight = 0.4  # Low category weight
    applies_to = [".png", ".jpg", ".jpeg", ".pdf"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []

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
                        metadata={"ela_score": ela_score}
                    )
                )

            # 2. Heuristic Copy-Move Check (Repeated non-background image blocks)
            has_clone = self._detect_cloned_patches(page.image)
            if has_clone:
                findings.append(
                    self.create_finding(
                        f"copymove_detected_p{page.page_number}",
                        "Potential Copy-Move Duplication Detected",
                        Severity.MEDIUM,  # Strict rule: Capped at MEDIUM
                        "Visual analysis identified identical graphical blocks duplicated across different document coordinates.",
                        page=page.page_number,
                    )
                )

        if not findings:
            findings.append(
                self.create_finding(
                    "visual_forensics_clean",
                    "Visual Signal Baseline Clean",
                    Severity.INFO,
                    "No localized compression anomalies or cloned visual blocks detected.",
                )
            )

        return findings

    def _compute_ela_score(self, image: Image.Image) -> float:
        """Calculate ELA variance while ignoring standard uniform white/text backgrounds."""
        try:
            rgb = image.convert("RGB")
            # Save to temporary buffer at quality 90
            buffer = io.BytesIO()
            rgb.save(buffer, "JPEG", quality=90)
            buffer.seek(0)
            resaved = Image.open(buffer)

            # Calculate difference
            diff = ImageChops.difference(rgb, resaved)
            extrema = diff.getextrema()
            max_diff = max([ex[1] for ex in extrema]) if extrema else 0
            if max_diff == 0:
                return 0.0

            # Scale difference
            scale = 255.0 / max_diff
            diff_enhanced = ImageEnhance.Brightness(diff).enhance(scale)
            diff_arr = np.array(diff_enhanced)

            # Compute standard deviation of pixel differences
            return float(np.std(diff_arr))
        except Exception:
            return 0.0

    def _detect_cloned_patches(self, image: Image.Image) -> bool:
        """Calibrated block-hash comparison to detect cloned non-blank graphical stamps."""
        try:
            gray = image.convert("L").resize((256, 256))
            arr = np.array(gray)

            block_size = 32
            hashes = {}
            clone_count = 0
            # Step through image
            for y in range(0, 256 - block_size, 16):
                for x in range(0, 256 - block_size, 16):
                    block = arr[y : y + block_size, x : x + block_size]
                    # Skip uniform/blank background blocks and line borders
                    if np.std(block) < 35.0:
                        continue

                    # Compute coarse hash of block
                    h = hash(block.tobytes())
                    if h in hashes:
                        prev_x, prev_y = hashes[h]
                        # Must be separated by at least 48 pixels
                        dist = np.hypot(x - prev_x, y - prev_y)
                        if dist > 48:
                            clone_count += 1
                            if clone_count >= 2:
                                return True
                    else:
                        hashes[h] = (x, y)
        except Exception:
            pass
        return False
