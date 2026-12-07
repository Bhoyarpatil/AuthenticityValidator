"""Tesseract OCR wrapper (no third-party Python binding, nothing written to disk).

The page image is piped to the Tesseract binary through stdin and the result is read from stdout in TSV form,
so we get both text and word boxes from one run.  Word boxes feed the text-style forensics check.
"""
import io
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from PIL import Image

from app.config import settings
from app.core.logging import logger

OCR_TIMEOUT_SECONDS = 90
PREFERRED_LANGS = ("eng", "hin", "mar")


@dataclass
class OcrResult:
    """OCR output for one page image (coordinates are in the original image's pixel space)."""
    text: str = ""
    words: list[dict[str, Any]] = field(default_factory=list)
    mean_confidence: float | None = None
    language: str = ""
    error: str | None = None


def tesseract_command() -> str | None:
    """Return the Tesseract executable path or None if unavailable."""
    return settings.TESSERACT_CMD or shutil.which("tesseract")


@lru_cache(maxsize=4)
def _probe(cmd: str) -> tuple[bool, tuple[str, ...]]:
    try:
        proc = subprocess.run([cmd, "--list-langs"], capture_output=True, text=True, timeout=10, check=False)
        if proc.returncode == 0:
            langs = [
                ln.strip() for ln in proc.stdout.splitlines()
                if ln.strip() and not ln.startswith("List of") and not ln.startswith("Found")
            ]
            return True, tuple(langs)
    except Exception as exc:  # pragma: no cover - environment dependent
        logger.warning(f"Tesseract probe failed: {type(exc).__name__}")
    return False, ()


def tesseract_info() -> tuple[bool, list[str]]:
    """(available, installed languages) – cached so we do not spawn a process per request."""
    cmd = tesseract_command()
    if not cmd:
        return False, []
    ok, langs = _probe(cmd)
    return ok, list(langs)


def ocr_languages() -> str:
    """Language string to use (eng+hin+mar where installed, always at least eng)."""
    _, installed = tesseract_info()
    chosen = [lang for lang in PREFERRED_LANGS if lang in installed]
    return "+".join(chosen) if chosen else "eng"


def _prepare(image: Image.Image) -> tuple[bytes, float]:
    """Upscale small images (Tesseract works best near 300 dpi) and encode as PNG in memory."""
    img = image.convert("RGB")
    scale = 1.0
    if img.width < 1600:
        scale = min(3.0, 1600.0 / img.width)
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), scale


def ocr_image(image: Image.Image, lang: str | None = None) -> OcrResult:
    """Run Tesseract on an image and return text + word boxes. Never raises; errors are reported in `.error`."""
    cmd = tesseract_command()
    if not cmd:
        return OcrResult(error="tesseract_not_installed")
    lang = lang or ocr_languages()
    try:
        png, scale = _prepare(image)
        proc = subprocess.run(
            [cmd, "stdin", "stdout", "-l", lang, "--psm", "3", "tsv"],
            input=png, capture_output=True, timeout=OCR_TIMEOUT_SECONDS, check=False,
        )
        if proc.returncode != 0:
            return OcrResult(language=lang, error=f"tesseract_exit_{proc.returncode}")
        return _parse_tsv(proc.stdout.decode("utf-8", errors="replace"), scale, lang)
    except subprocess.TimeoutExpired:
        return OcrResult(language=lang, error="tesseract_timeout")
    except Exception as exc:
        return OcrResult(language=lang, error=f"tesseract_error_{type(exc).__name__}")


def _parse_tsv(tsv: str, scale: float, lang: str) -> OcrResult:
    lines: dict[tuple[int, int, int], list[dict[str, Any]]] = {}
    order: list[tuple[int, int, int]] = []
    confs: list[float] = []
    for row in tsv.splitlines()[1:]:
        parts = row.split("\t")
        if len(parts) < 12:
            continue
        try:
            level = int(parts[0])
            if level != 5:  # words only
                continue
            conf = float(parts[10])
            text = parts[11].strip()
            if not text or conf < 0:
                continue
            key = (int(parts[2]), int(parts[3]), int(parts[4]))
            word = {
                "text": text,
                "conf": conf,
                "left": int(int(parts[6]) / scale),
                "top": int(int(parts[7]) / scale),
                "width": max(1, int(int(parts[8]) / scale)),
                "height": max(1, int(int(parts[9]) / scale)),
                "line": len(order) if key not in lines else order.index(key),
            }
        except ValueError:
            continue
        if key not in lines:
            lines[key] = []
            order.append(key)
        word["line"] = order.index(key)
        lines[key].append(word)
        confs.append(conf)

    text_lines = [" ".join(w["text"] for w in lines[k]) for k in order]
    words = [w for k in order for w in lines[k]]
    return OcrResult(
        text="\n".join(text_lines),
        words=words,
        mean_confidence=(sum(confs) / len(confs)) if confs else None,
        language=lang,
    )

