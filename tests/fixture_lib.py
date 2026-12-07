"""Deterministic, code-generated fixtures for the hardening phases (no binary blobs, no fixture-name logic in app code).

Every builder is a pure function of its arguments (fixed RNG seeds, reportlab invariant mode), so tests are
reproducible. These builders are used by the false-positive audit (genuine variety) and the tamper variant audit.
"""
from __future__ import annotations

import io
import random
from pathlib import Path

import numpy as np
import pikepdf
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.checks.checksums import generate_verhoeff_check_digit

# ----------------------------------------------------------------------------------------------- identifiers


def aadhaar(prefix11: str = "42918365104") -> str:
    """Valid 12-digit Aadhaar-style number (Verhoeff) formatted 4-4-4."""
    digits = prefix11 + str(generate_verhoeff_check_digit(prefix11))
    return f"{digits[0:4]} {digits[4:8]} {digits[8:12]}"


def bad_aadhaar(prefix11: str = "42918365104") -> str:
    good = aadhaar(prefix11).replace(" ", "")
    wrong = str((int(good[-1]) + 3) % 10)
    d = good[:-1] + wrong
    return f"{d[0:4]} {d[4:8]} {d[8:12]}"


# ----------------------------------------------------------------------------------------------- fonts

_LATIN_CANDIDATES = [
    "C:\\Windows\\Fonts\\arial.ttf",
    "C:\\Windows\\Fonts\\calibri.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
]
_DEVA_CANDIDATES = [
    "C:\\Windows\\Fonts\\Nirmala.ttc",
    "C:\\Windows\\Fonts\\nirmala.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]


def _font(candidates: list[str], size: int) -> ImageFont.ImageFont:
    for c in candidates:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                continue
    return ImageFont.load_default(size)


def latin_font(size: int = 30) -> ImageFont.ImageFont:
    return _font(_LATIN_CANDIDATES, size)


def deva_font(size: int = 30) -> ImageFont.ImageFont:
    return _font(_DEVA_CANDIDATES, size)


# ----------------------------------------------------------------------------------------------- PDF builders


def _fmt_marks(subjects: list[tuple[str, int, int]], total: int | None, total_max: int | None, pct: str | None) -> list[str]:
    lines = ["Subject Obtained Maximum"]
    for name, obt, mx in subjects:
        lines.append(f"{name} {obt} {mx}")
    if total is not None:
        lines.append(f"Total {total} {total_max if total_max is not None else sum(s[2] for s in subjects)}")
    if pct is not None:
        lines.append(f"Percentage: {pct}")
    return lines


DEFAULT_SUBJECTS = [("English", 78, 100), ("Mathematics", 85, 100), ("Science", 72, 100),
                    ("Social Science", 66, 100), ("Hindi", 81, 100)]


def marksheet_lines(
    name: str = "Priya Nair",
    dob: str = "12/08/2006",
    reg_id: str | None = None,
    subjects: list[tuple[str, int, int]] | None = None,
    total: int | str | None = "auto",
    pct: str | None = "auto",
    issue: str = "20/06/2022",
    board: str = "STATE BOARD OF SECONDARY EDUCATION",
    extra: list[str] | None = None,
) -> list[str]:
    subjects = subjects or DEFAULT_SUBJECTS
    s_obt = sum(s[1] for s in subjects)
    s_max = sum(s[2] for s in subjects)
    total_v = s_obt if total == "auto" else total
    pct_v = f"{s_obt / s_max * 100:.2f}" if pct == "auto" else pct
    lines = [board, "STATEMENT OF MARKS - SECONDARY SCHOOL EXAMINATION", "",
             f"Candidate Name: {name}", f"Date of Birth: {dob}", f"Registration ID: {reg_id or aadhaar()}", ""]
    lines += _fmt_marks(subjects, total_v if total_v is not None else None, s_max, pct_v)
    lines += ["Result: PASS", f"Issue Date: {issue}", ""]
    if extra:
        lines += extra
    lines += ["Controller of Examinations"]
    return lines


def make_pdf(
    lines: list[str],
    producer: str | None = "ReportLab PDF Library - www.reportlab.com",
    creator: str | None = "(unspecified)",
    title: str | None = None,
    author: str | None = None,
    trailer_id: str = "same",  # same | differ | none
    font: str = "Helvetica",
    font_size: int = 12,
    invariant: bool = True,
    page_size=A4,
) -> bytes:
    """Create a one-page text PDF, then apply producer metadata/trailer ID policy via pikepdf."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=page_size, invariant=1 if invariant else 0)
    if title:
        c.setTitle(title)
    y = page_size[1] - 70
    for line in lines:
        c.setFont(font, font_size)
        c.drawString(60, y, line)
        y -= font_size * 1.9
        if y < 60:
            c.showPage()
            y = page_size[1] - 70
    c.save()
    return _postprocess_pdf(buf.getvalue(), producer, creator, title, author, trailer_id)


def _postprocess_pdf(raw: bytes, producer, creator, title, author, trailer_id: str) -> bytes:
    with pikepdf.Pdf.open(io.BytesIO(raw)) as pdf:
        info = pdf.docinfo
        for key, val in (("/Producer", producer), ("/Creator", creator), ("/Title", title), ("/Author", author)):
            if val is None:
                if key in info:
                    del info[key]
            else:
                info[key] = val
        rng = random.Random(7)
        id0 = bytes(rng.getrandbits(8) for _ in range(16))
        id1 = bytes(rng.getrandbits(8) for _ in range(16))
        if trailer_id == "none":
            if "/ID" in pdf.trailer:
                del pdf.trailer["/ID"]
        elif trailer_id == "differ":
            pdf.trailer["/ID"] = pikepdf.Array([pikepdf.String(id0), pikepdf.String(id1)])
        else:
            pdf.trailer["/ID"] = pikepdf.Array([pikepdf.String(id0), pikepdf.String(id0)])
        out = io.BytesIO()
        pdf.save(out)
        return out.getvalue()


def append_incremental_update(pdf_bytes: bytes, new_title: str = "Revised Title") -> bytes:
    """Legitimate single incremental save (what Acrobat/Preview does when you e.g. add a title). Only the /Info
    dictionary changes; page content is untouched."""
    from pypdf import PdfWriter
    writer = PdfWriter(io.BytesIO(pdf_bytes), incremental=True)
    writer.add_metadata({"/Title": new_title})
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


_GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin(base14: str = "27ABCDE1234F1Z") -> str:
    """Valid GSTIN built with the published modulo-36 algorithm (implemented independently of app code)."""
    factor, total = 2, 0
    for ch in reversed(base14):
        d = factor * _GST_CHARS.index(ch)
        factor = 1 if factor == 2 else 2
        total += d // 36 + d % 36
    return base14 + _GST_CHARS[(36 - (total % 36)) % 36]


def invoice_pdf(n_rows: int = 18, seed: int = 3, valid_gstin: bool = True) -> bytes:
    """Invoice with many numbers (qty, rates, tax, 12-digit order id)."""
    rng = random.Random(seed)
    g = gstin()
    if not valid_gstin:
        g = g[:-1] + ("0" if g[-1] != "0" else "1")
    lines = ["TAX INVOICE", "Seller: Shree Traders Pvt Ltd", f"GSTIN: {g}",
             "Order ID: 202511230045", "Invoice Date: 12/11/2025", ""]
    lines.append("Item Qty Rate Amount")
    sub = 0
    for i in range(n_rows):
        qty, rate = rng.randint(1, 9), rng.randint(40, 900)
        amt = qty * rate
        sub += amt
        lines.append(f"Item{i + 1:02d} {qty} {rate} {amt}")
    cgst = round(sub * 0.09)
    lines += [f"Subtotal: {sub}", f"CGST 9%: {cgst}", f"SGST 9%: {cgst}", f"Total: {sub + 2 * cgst}"]
    return make_pdf(lines, producer="ReportLab PDF Library - www.reportlab.com")


def twelve_digit_non_aadhaar_pdf(kind: str = "order") -> bytes:
    """Documents containing 12-digit numbers that are NOT Aadhaar (must never trip Verhoeff)."""
    number = {"order": "Order ID: 202511230045", "phone": "Contact: 919876543210 (country code + mobile)",
              "enroll": "Enrollment No: 110022003344", "ref": "Reference: 556677889900"}[kind]
    lines = ["COLLEGE OF ENGINEERING", "STUDENT RECORD", "Candidate Name: Rohan Kulkarni",
             "Date of Birth: 03/02/2004", number, "Issue Date: 15/07/2025", "Registrar"]
    return make_pdf(lines)


# ----------------------------------------------------------------------------------------------- raster builders


def render_text_image(lines: list[str], size=(1240, 1754), font_px: int = 34, deva: bool = False,
                      bg=(255, 255, 255), fg=(20, 20, 30), line_gap: int = 24, seal: bool = False,
                      logo_repeats: int = 0, blank_rows: int = 0, table_borders: bool = False) -> Image.Image:
    img = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(img)
    f = deva_font(font_px) if deva else latin_font(font_px)
    y = 90
    for line in lines:
        d.text((90, y), line, font=f, fill=fg)
        y += font_px + line_gap
    if table_borders:  # long, regular rules + cell borders - structurally repetitive but legitimate
        for r in range(12):
            yy = 900 + r * 60
            d.line([(90, yy), (1150, yy)], fill=(90, 90, 90), width=2)
        for cx in (90, 400, 700, 1150):
            d.line([(cx, 900), (cx, 900 + 11 * 60)], fill=(90, 90, 90), width=2)
    if blank_rows:
        for r in range(blank_rows):  # identical empty form rows (box outlines) - legit repetition
            yy = 1100 + r * 50
            d.rectangle([90, yy, 1150, yy + 36], outline=(120, 120, 120), width=2)
    if logo_repeats:  # header logo repeated as a letterhead watermark band - legitimate repetition
        for k in range(logo_repeats):
            _draw_emblem(d, 90 + k * 260, 1500, 90)
    if seal:
        _draw_emblem(d, 950, 1450, 120)
    return img


def _draw_emblem(d: ImageDraw.ImageDraw, x: int, y: int, r: int) -> None:
    d.ellipse([x, y, x + 2 * r, y + 2 * r], outline=(160, 30, 30), width=5)
    d.ellipse([x + r // 3, y + r // 3, x + 2 * r - r // 3, y + 2 * r - r // 3], outline=(160, 30, 30), width=3)
    d.polygon([(x + r, y + r // 2), (x + r + r // 4, y + r), (x + r, y + 3 * r // 2), (x + r - r // 4, y + r)],
              fill=(160, 30, 30))


def to_png(img: Image.Image) -> bytes:
    b = io.BytesIO()
    img.save(b, format="PNG")
    return b.getvalue()


def to_jpeg(img: Image.Image, quality: int = 88, exif: dict | None = None) -> bytes:
    b = io.BytesIO()
    kwargs = {"format": "JPEG", "quality": quality}
    if exif:
        ex = Image.Exif()
        for tag, val in exif.items():
            ex[tag] = val
        kwargs["exif"] = ex
    img.convert("RGB").save(b, **kwargs)
    return b.getvalue()


def scanify(img: Image.Image, angle: float = 1.2, noise_sigma: float = 6.0, seed: int = 11, blur: bool = True) -> Image.Image:
    """Simulate a flatbed scan: slight rotation, paper tint, Gaussian noise."""
    from PIL import ImageFilter
    rot = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(250, 250, 248))
    if blur:
        rot = rot.filter(ImageFilter.GaussianBlur(0.6))
    arr = np.array(rot).astype(np.float32)
    rng = np.random.default_rng(seed)
    arr += rng.normal(0, noise_sigma, arr.shape)
    arr = arr * np.array([1.0, 0.99, 0.96])  # warm paper tint
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def phone_photo(img: Image.Image, seed: int = 5, perspective: bool = True) -> Image.Image:
    """Simulate a phone photo of a document: perspective tilt, uneven lighting gradient, sensor noise."""
    w, h = img.size
    out = img
    if perspective:
        coeffs = (1, 0.02, 0, 0.015, 1, 0, 0.00001, 0.00002)
        out = img.transform((w, h), Image.PERSPECTIVE, coeffs, resample=Image.BICUBIC, fillcolor=(80, 80, 80))
    arr = np.array(out).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    grad = 0.82 + 0.18 * (xx / w) * (1 - 0.4 * yy / h)
    arr *= grad[..., None]
    rng = np.random.default_rng(seed)
    arr += rng.normal(0, 4.0, arr.shape)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


PHONE_EXIF = {271: "Xiaomi", 272: "Redmi Note 11", 305: "MIUI Camera 1.0", 306: "2025:11:12 10:21:05"}


def marksheet_image(font_px: int = 34, **kw) -> Image.Image:
    """Marksheet raster. kw are forwarded to marksheet_lines()."""
    return render_text_image(marksheet_lines(**kw), font_px=font_px)
