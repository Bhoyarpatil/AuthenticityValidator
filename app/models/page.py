"""Unified Page and DocumentBundle data structures for multi-format ingestion."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image


@dataclass
class Page:
    """Unified representation of a single document page."""
    page_number: int  # 1-indexed
    width: float      # points or pixels
    height: float     # points or pixels
    text: str = ""    # extracted native digital text
    ocr_text: str = "" # extracted OCR text (if executed)
    image: Image.Image | None = None  # rendered page image for visual forensics
    metadata: dict[str, Any] = field(default_factory=dict)
    ocr_words: list[dict[str, Any]] = field(default_factory=list)  # word boxes from OCR (text, conf, box)
    ocr_attempted: bool = False
    ocr_error: str | None = None

    @property
    def combined_text(self) -> str:
        """Return combined digital and OCR text."""
        parts = []
        if self.text.strip():
            parts.append(self.text.strip())
        if self.ocr_text.strip() and self.ocr_text.strip() not in self.text:
            parts.append(self.ocr_text.strip())
        return "\n".join(parts)


@dataclass
class DocumentBundle:
    """Complete bundle containing document bytes, metadata, and extracted pages."""
    filename: str
    extension: str
    mime_type: str
    raw_bytes: bytes
    sha256: str
    file_size_bytes: int
    temp_path: Path | None = None  # Uploads are processed in memory; kept only for API compatibility
    pages: list[Page] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def text_is_ocr(self) -> bool:
        """True when the readable text exists only because OCR produced it (digits may be misread)."""
        has_native = any(p.text.strip() for p in self.pages)
        has_ocr = any(p.ocr_text.strip() for p in self.pages)
        return has_ocr and not has_native

    @property
    def full_text(self) -> str:
        """Return all text extracted across all pages."""
        return "\n--- Page Break ---\n".join(p.combined_text for p in self.pages)

    @property
    def page_count(self) -> int:
        return len(self.pages)
