"""Text style consistency inside a line, measured on OCR word boxes (weak signal, P8).

When a value is replaced with text in a different font size/weight, the stroke thickness of the new words differs
from the other words on the same line.  Stroke thickness is independent of letter shapes (unlike word-box height,
which changes with ascenders/descenders), so it is a robust cue.  Needs readable OCR boxes and text tall enough
(>= MIN_WORD_HEIGHT px) for stable stroke measurement; otherwise the check reports "not performed".
This is a WEAK signal: forms legitimately mix bold labels with regular values, so it is capped at MEDIUM.
"""
from collections import defaultdict
from typing import Any

import cv2
import numpy as np

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity

MIN_WORD_HEIGHT = 14
MIN_WORD_CHARS = 3
STROKE_RATIO_LIMIT = 1.45


def stroke_width(gray_crop: np.ndarray) -> float | None:
    """Approximate stroke thickness (px) of dark text in a grayscale crop via the distance-transform ridge."""
    if gray_crop.size == 0 or gray_crop.shape[0] < 6 or gray_crop.shape[1] < 6:
        return None
    _, ink = cv2.threshold(gray_crop, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if int(ink.sum()) < 20:
        return None
    dt = cv2.distanceTransform(ink.astype(np.uint8), cv2.DIST_L2, 3)
    ridge = (dt == cv2.dilate(dt, np.ones((3, 3), np.uint8))) & (dt >= 1.0)
    if int(ridge.sum()) < 5:
        return None
    return float(2.0 * np.median(dt[ridge]))


class TextStyleCheck(BaseCheck):
    """Flags lines whose words have clearly different stroke thickness (possible replaced text)."""

    id = "text_style"
    name = "Text Style Consistency (OCR)"
    category = "weak_image_signals"
    weight = 0.4
    applies_to = [".png", ".jpg", ".jpeg", ".pdf"]
    priority = 55

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        pages = [p for p in bundle.pages if p.image is not None and p.ocr_words]
        if not pages:
            return []  # nothing OCR'd (digital document or OCR unavailable): covered by other checks' wording

        findings: list[Finding] = []
        measured_lines = 0
        for page in pages:
            gray = np.asarray(page.image.convert("L"))
            by_line: dict[int, list[tuple[dict[str, Any], float]]] = defaultdict(list)
            for w in page.ocr_words:
                if w["height"] < MIN_WORD_HEIGHT or len(w["text"]) < MIN_WORD_CHARS or w["conf"] < 60:
                    continue
                pad = 2
                y0, y1 = max(0, w["top"] - pad), min(gray.shape[0], w["top"] + w["height"] + pad)
                x0, x1 = max(0, w["left"] - pad), min(gray.shape[1], w["left"] + w["width"] + pad)
                sw = stroke_width(gray[y0:y1, x0:x1])
                if sw:
                    by_line[w["line"]].append((w, sw))
            for line_id, items in by_line.items():
                if len(items) < 2:
                    continue
                measured_lines += 1
                widths = [sw for _, sw in items]
                ratio = max(widths) / max(min(widths), 0.1)
                if ratio > STROKE_RATIO_LIMIT:
                    thick = max(items, key=lambda it: it[1])[0]["text"]
                    thin = min(items, key=lambda it: it[1])[0]["text"]
                    findings.append(self.create_finding(
                        f"style_mismatch_p{page.page_number}_l{line_id}", "Inconsistent Text Style Within A Line",
                        Severity.MEDIUM,
                        f"Words on the same line differ in stroke thickness by {ratio:.2f}x "
                        f"('{thick[:20]}' vs '{thin[:20]}'), which can indicate replaced text in a different font "
                        "or size. Weak signal: forms may legitimately mix bold labels and regular values.",
                        page=page.page_number, metadata={"stroke_ratio": round(ratio, 2)}))
        if not findings and measured_lines:
            findings.append(self.create_finding(
                "style_consistent", "Text Style Consistent Within Lines", Severity.INFO,
                f"Stroke thickness was consistent across words on {measured_lines} measured line(s). "
                "This is not proof of authenticity.", metadata={"evaluated": True}))
        elif not findings:
            findings.append(self.create_finding(
                "style_not_measurable", "Text Style Check: Not Performed (Text Too Small Or Unclear)", Severity.INFO,
                "OCR word boxes were too small or low-confidence for reliable stroke measurement.",
                metadata={"not_performed": True}))
        return findings

