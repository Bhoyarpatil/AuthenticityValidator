"""Independent fixture generator for the audit (does NOT import tests/ or redteam/ code).

All content is synthetic. Writes into audit/fixtures/. Ground truth for every file is recorded in
audit/fixtures/manifest.json  ->  {file: {"truth": "genuine"|"tampered"|"invalid", "note": ...}}
"""
import io
import json
import random
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import docx
import numpy as np
import pikepdf
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent.parent / "fixtures"
OUT.mkdir(parents=True, exist_ok=True)
MANIFEST: dict[str, dict] = {}
rnd = random.Random(1234)
np.random.seed(1234)

FONTS = Path("C:/Windows/Fonts")
ARIAL, ARIALB = str(FONTS / "arial.ttf"), str(FONTS / "arialbd.ttf")
TIMES, TIMESB = str(FONTS / "times.ttf"), str(FONTS / "timesbd.ttf")
NIRMALA = str(FONTS / "Nirmala.ttc")


def reg(name: str, truth: str, note: str) -> None:
    MANIFEST[name] = {"truth": truth, "note": note}


# ---------------------------------------------------------------- independent checksum implementations
_D = [[0,1,2,3,4,5,6,7,8,9],[1,2,3,4,0,6,7,8,9,5],[2,3,4,0,1,7,8,9,5,6],[3,4,0,1,2,8,9,5,6,7],[4,0,1,2,3,9,5,6,7,8],
      [5,9,8,7,6,0,4,3,2,1],[6,5,9,8,7,1,0,4,3,2],[7,6,5,9,8,2,1,0,4,3],[8,7,6,5,9,3,2,1,0,4],[9,8,7,6,5,4,3,2,1,0]]
_P = [[0,1,2,3,4,5,6,7,8,9],[1,5,7,6,2,8,3,0,9,4],[5,8,0,3,7,9,6,1,4,2],[8,9,1,6,0,4,3,5,2,7],[9,4,5,3,1,2,6,8,7,0],
      [4,2,8,6,5,7,3,9,0,1],[2,7,9,3,8,0,6,4,1,5],[7,0,4,6,9,1,3,2,5,8]]
_INV = [0,4,3,2,1,5,6,7,8,9]


def verhoeff_valid(s: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(s)):
        c = _D[c][_P[i % 8][int(ch)]]
    return c == 0


def verhoeff_digit(s: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(s)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    return str(_INV[c])


assert verhoeff_digit("236") == "3" and verhoeff_valid("2363") and not verhoeff_valid("2364")  # published test vector

GST_CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check(g14: str) -> str:
    factor, total = 2, 0
    for ch in reversed(g14):
        d = factor * GST_CH.index(ch)
        factor = 1 if factor == 2 else 2
        total += d // 36 + d % 36
    return GST_CH[(36 - total % 36) % 36]


assert gstin_check("27AAPFU0939F1Z") == "V"  # published sample GSTIN 27AAPFU0939F1ZV


def valid_id12(base11: str = "47291836405") -> str:
    return base11 + verhoeff_digit(base11)


def grouped(s: str) -> str:
    return f"{s[:4]} {s[4:8]} {s[8:]}"


GOOD_ID = valid_id12()
BAD_ID = GOOD_ID[:-1] + str((int(GOOD_ID[-1]) + 3) % 10)
assert verhoeff_valid(GOOD_ID) and not verhoeff_valid(BAD_ID)


# ---------------------------------------------------------------- PDF helpers
def pdf_bytes(draw_fn, title: str = "", producer: str | None = None, creator: str | None = None,
              author: str | None = None) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, pageCompression=0)
    if title:
        c.setTitle(title)
    if producer is not None:
        c.setProducer(producer)
    if creator is not None:
        c.setCreator(creator)
    if author is not None:
        c.setAuthor(author)
    draw_fn(c)
    c.showPage()
    c.save()
    return buf.getvalue()


def draw_certificate(c, reg_id=GOOD_ID, issue="12/05/2023", expiry="11/05/2028", name="Ananya Krishnan",
                     grade="First Class with Distinction"):
    c.setFont("Times-Bold", 22)
    c.drawCentredString(297, 780, "NORTHERN PEAK UNIVERSITY")
    c.setFont("Times-Roman", 15)
    c.drawCentredString(297, 745, "Office of the Controller of Examinations")
    c.setFont("Times-Bold", 18)
    c.drawCentredString(297, 700, "CERTIFICATE OF COMPLETION")
    c.setFont("Helvetica", 12)
    c.drawString(70, 640, "This is to certify that")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(70, 618, f"Name: {name}")
    c.setFont("Helvetica", 12)
    c.drawString(70, 592, "has successfully completed the Bachelor of Science programme")
    c.drawString(70, 574, f"and has been awarded the grade: {grade}.")
    c.drawString(70, 530, f"Registration ID: {grouped(reg_id)}")
    c.drawString(70, 508, f"Issue Date: {issue}")
    c.drawString(70, 486, f"Valid Until: {expiry}")
    c.drawString(70, 420, "Authorized Signatory: Prof. Meera Iyer, Controller of Examinations")


def draw_marksheet_pdf(c, marks=(78, 85, 72, 66, 81), total=None, pct=None, name="Priya Nair", reg_id=GOOD_ID):
    subs = ["English", "Mathematics", "Science", "Social Science", "Hindi"]
    total = sum(marks) if total is None else total
    pct = f"{total / 500 * 100:.2f}" if pct is None else pct
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(297, 790, "STATE BOARD OF SECONDARY EDUCATION")
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(297, 765, "STATEMENT OF MARKS - SECONDARY SCHOOL EXAMINATION")
    c.setFont("Helvetica", 12)
    c.drawString(70, 720, f"Candidate Name: {name}")
    c.drawString(70, 700, f"Date of Birth: 12/08/2006")
    c.drawString(70, 680, f"Registration ID: {grouped(reg_id)}")
    c.drawString(70, 660, "Seat No: 4521879")
    y = 620
    c.setFont("Helvetica-Bold", 12)
    c.drawString(70, y, "Subject"); c.drawString(300, y, "Obtained"); c.drawString(400, y, "Maximum")
    c.setFont("Helvetica", 12)
    for s, m in zip(subs, marks):
        y -= 22
        c.drawString(70, y, s); c.drawString(300, y, str(m)); c.drawString(400, y, "100")
    y -= 26
    c.setFont("Helvetica-Bold", 12)
    c.drawString(70, y, "Total"); c.drawString(300, y, str(total)); c.drawString(400, y, "500")
    c.setFont("Helvetica", 12)
    c.drawString(70, y - 24, f"Percentage: {pct}")
    c.drawString(70, y - 44, "Result: PASS")
    c.drawString(70, y - 64, "Issue Date: 20/06/2022")


def draw_invoice(c):
    g14 = "27AAPFU0939F1Z"
    gst = g14 + gstin_check(g14)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(70, 780, "TAX INVOICE")
    c.setFont("Helvetica", 11)
    c.drawString(70, 750, "Maple Office Supplies Pvt Ltd")
    c.drawString(70, 734, f"GSTIN: {gst}")
    c.drawString(70, 710, "Invoice No: 202400123456")
    c.drawString(70, 694, "Invoice Date: 04/03/2024")
    c.drawString(70, 670, "Bill To: Hillview College")
    c.drawString(70, 640, "Item            Qty   Unit Price   Amount")
    c.drawString(70, 620, "A4 paper ream    10      300        3000")
    c.drawString(70, 604, "Toner cartridge   2     2500        5000")
    c.drawString(70, 580, "Subtotal: 8000   CGST 9%: 720   SGST 9%: 720   Total: 9440")


def draw_student_id(c):
    c.setFont("Helvetica-Bold", 16)
    c.drawString(70, 780, "HILLVIEW COLLEGE - IDENTITY CARD")
    c.setFont("Helvetica", 12)
    c.drawString(70, 740, "Student Name: Rahul Menon")
    c.drawString(70, 720, "Student ID: 202300451289")   # genuine-style 12-digit ID with NO Verhoeff protection
    c.drawString(70, 700, "Programme: B.Com")
    c.drawString(70, 680, "Valid Until: 31/03/2026")
    c.drawString(70, 660, "Issue Date: 01/07/2023")


def draw_paper(c, doi="10.1038/nature14539", title="Deep learning"):
    c.setFont("Helvetica-Bold", 14)
    c.drawString(60, 780, title)
    c.setFont("Helvetica", 11)
    c.drawString(60, 760, "Yann LeCun, Yoshua Bengio, Geoffrey Hinton")
    c.drawString(60, 744, "Nature 521, 436-444 (2015)")
    c.drawString(60, 720, "Abstract: Deep learning allows computational models that are composed of multiple processing")
    c.drawString(60, 706, "layers to learn representations of data with multiple levels of abstraction.")
    c.drawString(60, 680, f"DOI: {doi}")
    c.drawString(60, 650, "References: 1. Krizhevsky, A. et al. ImageNet classification. NIPS (2012).")


# ---------------------------------------------------------------- image helpers
def font(path: str, size: int, index: int = 0):
    return ImageFont.truetype(path, size, index=index) if path.endswith(".ttc") else ImageFont.truetype(path, size)


def draw_seal(img: Image.Image, cx: int, cy: int, r: int = 90):
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(20, 40, 120), width=5)
    d.ellipse([cx - r + 14, cy - r + 14, cx + r - 14, cy + r - 14], outline=(20, 40, 120), width=2)
    f = font(ARIALB, 20)
    d.text((cx - 55, cy - 30), "OFFICIAL", fill=(20, 40, 120), font=f)
    d.text((cx - 38, cy), "SEAL", fill=(20, 40, 120), font=f)
    for k in range(12):
        ang = k * 30 * np.pi / 180
        d.line([cx + (r - 14) * np.cos(ang), cy + (r - 14) * np.sin(ang),
                cx + (r - 28) * np.cos(ang), cy + (r - 28) * np.sin(ang)], fill=(20, 40, 120), width=3)


def marksheet_image(marks=(78, 85, 72, 66, 81), total=None, pct=None, name="Priya Nair", reg_id=GOOD_ID,
                    issue="20/06/2022", dob="12/08/2006", seal=True, size=(1240, 1754)) -> Image.Image:
    subs = ["English", "Mathematics", "Science", "Social Science", "Hindi"]
    total = sum(marks) if total is None else total
    pct = f"{total / 500 * 100:.2f}" if pct is None else pct
    img = Image.new("RGB", size, (252, 250, 245))
    d = ImageDraw.Draw(img)
    d.rectangle([30, 30, size[0] - 30, size[1] - 30], outline=(40, 40, 60), width=4)
    d.text((size[0] // 2 - 450, 90), "STATE BOARD OF SECONDARY EDUCATION", fill=(15, 15, 40), font=font(ARIALB, 44))
    d.text((120, 170), "STATEMENT OF MARKS - SECONDARY SCHOOL EXAMINATION", fill=(15, 15, 40), font=font(ARIALB, 30))
    f, fb = font(ARIAL, 32), font(ARIALB, 32)
    rows = [f"Candidate Name: {name}", f"Date of Birth: {dob}", f"Registration ID: {grouped(reg_id)}", "Seat No: 4521879"]
    y = 270
    for r in rows:
        d.text((120, y), r, fill=(20, 20, 30), font=f)
        y += 52
    y += 30
    d.text((120, y), "Subject", fill=(20, 20, 30), font=fb)
    d.text((620, y), "Obtained", fill=(20, 20, 30), font=fb)
    d.text((880, y), "Maximum", fill=(20, 20, 30), font=fb)
    d.line([120, y + 44, 1100, y + 44], fill=(40, 40, 60), width=2)
    y += 62
    for s, m in zip(subs, marks):
        d.text((120, y), s, fill=(20, 20, 30), font=f)
        d.text((650, y), str(m), fill=(20, 20, 30), font=f)
        d.text((910, y), "100", fill=(20, 20, 30), font=f)
        y += 52
    d.line([120, y + 4, 1100, y + 4], fill=(40, 40, 60), width=2)
    y += 20
    d.text((120, y), "Total", fill=(20, 20, 30), font=fb)
    d.text((650, y), str(total), fill=(20, 20, 30), font=fb)
    d.text((910, y), "500", fill=(20, 20, 30), font=fb)
    y += 70
    d.text((120, y), f"Percentage: {pct}", fill=(20, 20, 30), font=f)
    d.text((120, y + 52), "Result: PASS", fill=(20, 20, 30), font=f)
    d.text((120, y + 104), f"Issue Date: {issue}", fill=(20, 20, 30), font=f)
    if seal:
        draw_seal(img, 980, y + 330)
    d.text((120, y + 380), "Controller of Examinations", fill=(20, 20, 30), font=f)
    return img


def scan_effect(img: Image.Image, rot=0.6, blur=0.7, noise=6.0, q=70) -> Image.Image:
    bg = (235, 230, 215)
    im = img.rotate(rot, resample=Image.BICUBIC, expand=False, fillcolor=bg).filter(ImageFilter.GaussianBlur(blur))
    arr = np.asarray(im).astype(np.float32)
    arr += np.random.normal(0, noise, arr.shape)
    arr *= np.array([1.0, 0.98, 0.93])  # warm paper tint
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def save_png(img, name, truth, note):
    img.save(OUT / name)
    reg(name, truth, note)


def save_jpg(img, name, truth, note, q=88):
    img.save(OUT / name, "JPEG", quality=q)
    reg(name, truth, note)


def write(name: str, data: bytes, truth: str, note: str):
    (OUT / name).write_bytes(data)
    reg(name, truth, note)


# ================================================================= GENUINE
cert = pdf_bytes(lambda c: draw_certificate(c), title="Certificate of Completion", producer="ReportLab PDF Library")
write("G01_certificate.pdf", cert, "genuine", "Digital certificate, valid Verhoeff reg id, consistent dates")
write("G02_marksheet.pdf", pdf_bytes(draw_marksheet_pdf, producer="ReportLab PDF Library"), "genuine",
      "Digital marksheet, arithmetic consistent, valid Verhoeff id")
base_mark_img = marksheet_image()
save_png(base_mark_img, "G03_marksheet.png", "genuine", "Clean image marksheet (rendered), consistent arithmetic")
save_jpg(scan_effect(base_mark_img), "G04_marksheet_scan.jpg", "genuine", "Same marksheet as noisy tilted JPEG scan", q=70)
write("G05_invoice.pdf", pdf_bytes(draw_invoice, producer="ReportLab PDF Library"), "genuine",
      "Invoice with valid GSTIN and plain 12-digit invoice number")
write("G06_student_id_12digit.pdf", pdf_bytes(draw_student_id, producer="ReportLab PDF Library"), "genuine",
      "Genuine-style student ID whose 12-digit number has no Verhoeff scheme (should NOT be called fabricated)")
write("G07_paper_real_doi.pdf", pdf_bytes(draw_paper), "genuine", "Paper with real DOI 10.1038/nature14539 and matching title")
write("G08_canva_made_certificate.pdf",
      pdf_bytes(lambda c: draw_certificate(c, name="Karan Shah"), producer="Canva", creator="Canva"), "genuine",
      "Genuine-content certificate made with Canva (a legitimate design tool)")

# DOCX experience letter
d = docx.Document()
d.add_heading("Experience Letter", 1)
d.add_paragraph("Date: 15/05/2022")
d.add_paragraph("To whom it may concern,")
d.add_paragraph("Employee Name: Vikram Rao")
d.add_paragraph("Designation: Software Engineer")
d.add_paragraph("This is to certify that Vikram Rao worked with Orchid Systems from 01 March 2018 to 30 April 2022.")
d.add_paragraph("Issue Date: 15/05/2022")
d.add_paragraph("Authorized Signatory: Neha Kapoor, HR Manager")
d.core_properties.author = "Neha Kapoor"
d.core_properties.last_modified_by = "Neha Kapoor"
b = io.BytesIO(); d.save(b)
write("G09_experience_letter.docx", b.getvalue(), "genuine", "Consistent period and dates")

# multilingual images (genuine) --------------------------------------------------------------
def indic_marksheet(lang: str) -> tuple[Image.Image, list[str]]:
    img = Image.new("RGB", (1240, 1000), (252, 250, 245))
    d = ImageDraw.Draw(img)
    f, fb = font(NIRMALA, 38), font(NIRMALA, 44)
    if lang == "hi":
        lines = ["माध्यमिक शिक्षा बोर्ड", "गुणपत्रिका", "नाम: राहुल शर्मा", "जन्म तिथि: 12/08/2006",
                 "हिंदी 78 100", "गणित 85 100", "विज्ञान 72 100", "कुल 235 300", "प्रतिशत: 78.33", "दिनांक: 20/06/2022"]
    else:
        lines = ["महाराष्ट्र राज्य माध्यमिक शिक्षण मंडळ", "गुणपत्रक", "विद्यार्थ्याचे नाव: प्रिया नायर",
                 "जन्म दिनांक: 12/08/2006", "मराठी 78 100", "गणित 85 100", "विज्ञान 72 100", "एकूण 235 300",
                 "टक्केवारी: 78.33", "दिनांक: 20/06/2022"]
    y = 60
    for i, ln in enumerate(lines):
        d.text((100, y), ln, fill=(15, 15, 30), font=fb if i < 2 else f)
        y += 80
    return img, lines


for lang, nm in (("hi", "G10_hindi_marksheet.png"), ("mr", "G11_marathi_marksheet.png")):
    im, lines = indic_marksheet(lang)
    save_png(im, nm, "genuine", f"{lang} text image, consistent arithmetic (78+85+72=235; 235/300=78.33)")
    (OUT / (nm + ".truth.txt")).write_text("\n".join(lines), encoding="utf-8")
    save_jpg(scan_effect(im, noise=5, blur=0.6), nm.replace(".png", "_scan.jpg"), "genuine",
             f"{lang} text image degraded as a scan (JPEG q=70)", q=70)
    (OUT / (nm.replace(".png", "_scan.jpg") + ".truth.txt")).write_text("\n".join(lines), encoding="utf-8")

# English OCR ground truth (clean + scan)
eng_lines = ["STATE BOARD OF SECONDARY EDUCATION", "Candidate Name: Priya Nair", "Date of Birth: 12/08/2006",
             "Seat No: 4521879", "Percentage: 76.40", "Issue Date: 20/06/2022"]
(OUT / "G03_marksheet.png.truth.txt").write_text("\n".join(eng_lines), encoding="utf-8")
(OUT / "G04_marksheet_scan.jpg.truth.txt").write_text("\n".join(eng_lines), encoding="utf-8")

# ================================================================= TAMPERED
# T01 changed identifier digit -> Verhoeff fails
write("T01_changed_id_digit.pdf", pdf_bytes(lambda c: draw_certificate(c, reg_id=BAD_ID), producer="ReportLab PDF Library"),
      "tampered", "Registration ID last digit altered (checksum no longer valid)")

# T02 consistent forgery: raises every number consistently, all internal checks still hold
forged = (96, 97, 95, 94, 98)
write("T02_consistent_forged_marksheet.pdf",
      pdf_bytes(lambda c: draw_marksheet_pdf(c, marks=forged), producer="ReportLab PDF Library"), "tampered",
      "Marks inflated consistently (totals and percentage recomputed): no internal contradiction exists")

# T03 pixel edit: Mathematics 85 -> 95, total left at 382
im = base_mark_img.copy()
d = ImageDraw.Draw(im)
rows_y = {}
# locate the mathematics row y from layout constants used in marksheet_image
y0 = 270 + 52 * 4 + 30 + 62
math_y = y0 + 52 * 1
d.rectangle([640, math_y - 2, 760, math_y + 44], fill=(252, 250, 245))
d.text((650, math_y), "95", fill=(20, 20, 30), font=font(ARIAL, 32))
save_png(im, "T03_pixel_edit_mark_inconsistent_total.png", "tampered",
         "Pixel-level edit Mathematics 85->95 in same font; stated total (382) now wrong")

# T04 font replacement of candidate name (Times Bold vs Arial)
im = base_mark_img.copy()
d = ImageDraw.Draw(im)
d.rectangle([420, 268, 900, 316], fill=(252, 250, 245))
d.text((424, 266), "Rohit Mehra", fill=(20, 20, 30), font=font(TIMESB, 38))
save_png(im, "T04_name_replaced_other_font.png", "tampered", "Candidate name replaced using a different font/weight")

# T05 clone seal region to another location
im = base_mark_img.copy()
y_seal = 270 + 52 * 4 + 30 + 62 + 52 * 5 + 20 + 70 + 330  # = seal centre y used in marksheet_image
region = im.crop((980 - 100, y_seal - 100, 980 + 100, y_seal + 100))
im.paste(region, (140, y_seal - 100))
save_png(im, "T05_pasted_seal_region.png", "tampered", "Official seal cloned to a second location (copy-move)")

# T06a rewrite edit: modify the text inside the content stream and re-save with pikepdf (no incremental trace)
src = pdf_bytes(lambda c: draw_certificate(c), title="Certificate of Completion", producer="ReportLab PDF Library")
with pikepdf.open(io.BytesIO(src)) as pdf:
    page = pdf.pages[0]
    data = page.Contents.read_bytes()
    assert b"Distinction" in data
    page.Contents.write(data.replace(b"First Class with Distinction", b"Distinction with Gold Medal.."))
    out = io.BytesIO(); pdf.save(out)
write("T06a_text_layer_rewritten.pdf", out.getvalue(), "tampered", "Grade text edited in the content stream, file fully re-saved (no revisions)")

# T06b incremental update changing the same text, appended by hand
def incremental_edit(pdf: bytes, old: bytes, new: bytes) -> bytes:
    m = list(re.finditer(rb"(\d+) 0 obj\s*<<([^>]*)>>\s*stream\r?\n(.*?)endstream", pdf, re.DOTALL))
    target = next(x for x in m if old in x.group(3))
    objnum = int(target.group(1))
    body = target.group(3).replace(old, new)
    new_obj = f"{objnum} 0 obj\n<< /Length {len(body)} >>\nstream\n".encode() + body + b"\nendstream\nendobj\n"
    prev = int(re.findall(rb"startxref\s+(\d+)", pdf)[-1])
    root = re.findall(rb"/Root (\d+) 0 R", pdf)[-1].decode()
    size = re.findall(rb"/Size (\d+)", pdf)[-1].decode()
    info = re.findall(rb"/Info (\d+) 0 R", pdf)
    base = pdf if pdf.endswith(b"\n") else pdf + b"\n"
    off = len(base)
    xref_pos = off + len(new_obj)
    xref = f"xref\n{objnum} 1\n{off:010d} 00000 n \ntrailer\n<< /Size {size} /Root {root} 0 R ".encode()
    if info:
        xref += f"/Info {info[-1].decode()} 0 R ".encode()
    xref += f"/Prev {prev} >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    return base + new_obj + xref


inc = incremental_edit(src, b"First Class with Distinction", b"Distinction with Gold Medal..")
import pypdf  # noqa: E402
assert "Gold Medal" in pypdf.PdfReader(io.BytesIO(inc)).pages[0].extract_text()
write("T06b_text_layer_incremental.pdf", inc, "tampered", "Grade text changed via appended incremental update")

# T07 impossible dates
write("T07_impossible_dates.pdf",
      pdf_bytes(lambda c: draw_certificate(c, issue="12/05/2028", expiry="11/05/2023"), producer="ReportLab PDF Library"),
      "tampered", "Expiry (2023) precedes issue (2028)")
write("T07b_issue_before_birth.pdf",
      pdf_bytes(lambda c: (draw_marksheet_pdf(c),), producer="ReportLab PDF Library").replace(b"20/06/2022", b"20/06/2001"),
      "tampered", "Issue date changed to 2001 (before DOB 2006) by raw byte substitution")

# T08 JPEG laundering variants
im = base_mark_img.copy()
d = ImageDraw.Draw(im)
pct_y = 270 + 52 * 4 + 30 + 62 + 52 * 5 + 20 + 70
d.rectangle([380, pct_y - 2, 560, pct_y + 44], fill=(252, 250, 245))
d.text((384, pct_y), "86.40", fill=(20, 20, 30), font=font(ARIAL, 32))
launder = im.resize((int(im.width * 0.85), int(im.height * 0.85)), Image.LANCZOS)
b = io.BytesIO(); launder.save(b, "JPEG", quality=72); launder = Image.open(io.BytesIO(b.getvalue()))
b = io.BytesIO(); launder.resize(im.size, Image.BICUBIC).save(b, "JPEG", quality=65)
write("T08a_percentage_edit_laundered.jpg", b.getvalue(), "tampered",
      "Percentage edited 76.40->86.40, then resized and JPEG re-saved twice (laundering); percentage inconsistent with marks")

# consistent edit (all numbers changed coherently) then laundered
mk = (96, 97, 95, 94, 98)
im2 = marksheet_image(marks=mk, name="Priya Nair")
b = io.BytesIO(); im2.resize((int(im2.width * 0.85), int(im2.height * 0.85)), Image.LANCZOS).save(b, "JPEG", quality=72)
l2 = Image.open(io.BytesIO(b.getvalue()))
b = io.BytesIO(); l2.resize(im2.size, Image.BICUBIC).save(b, "JPEG", quality=65)
write("T08b_consistent_edit_laundered.jpg", b.getvalue(), "tampered",
      "All marks changed coherently, then laundered through resize + JPEG: arithmetic consistent")

# T09 online editor producer
write("T09_sejda_producer.pdf", pdf_bytes(lambda c: draw_certificate(c), producer="Sejda 4.0", creator="Sejda"),
      "tampered", "Genuine-looking content but Producer is an online PDF editor (weak signal)")

# T10 DOCX with tracked changes
d = docx.Document()
d.add_paragraph("Employee Name: Vikram Rao")
d.add_paragraph("Issue Date: 15/05/2022")
b = io.BytesIO(); d.save(b)
zin = zipfile.ZipFile(io.BytesIO(b.getvalue()))
out = io.BytesIO()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename == "word/document.xml":
            txt = data.decode()
            txt = txt.replace("Vikram Rao", "Vikram </w:t></w:r><w:ins w:id=\"1\" w:author=\"x\" w:date=\"2022-05-16T00:00:00Z\"><w:r><w:t>Rao Jr</w:t></w:r></w:ins><w:r><w:t>")
            data = txt.encode()
        zout.writestr(item, data)
write("T10_docx_tracked_changes.docx", out.getvalue(), "tampered", "Pending tracked insertion in the name")

# T11 PDF with embedded JavaScript (e.g. benign form script) – structural HIGH rule
pdfjs = pdf_bytes(lambda c: draw_certificate(c), producer="ReportLab PDF Library")
with pikepdf.open(io.BytesIO(pdfjs)) as pdf:
    pdf.Root.OpenAction = pikepdf.Dictionary(S=pikepdf.Name.JavaScript, JS=pikepdf.String("app.alert('hi');"))
    out = io.BytesIO(); pdf.save(out)
write("T11_embedded_javascript.pdf", out.getvalue(), "genuine",
      "Otherwise-genuine certificate carrying a benign JS OpenAction (real forms do this)")

# DOI tampers
write("T12_fake_doi.pdf", pdf_bytes(lambda c: draw_paper(c, doi="10.1038/zzfake99999x")), "tampered", "DOI does not exist")
write("T13_doi_title_mismatch.pdf", pdf_bytes(lambda c: draw_paper(c, title="A Survey of Medieval Pottery Glazes")),
      "tampered", "Real DOI attached to an unrelated title")
write("G12_paper_doi_trailing_period.pdf",
      pdf_bytes(lambda c: (draw_paper(c, doi="10.1038/nature14539."),)), "genuine", "Real DOI followed by sentence period")

# reference re-save: same content, different metadata/time -> app treats as 'independent' reference
write("R01_ref_same_content_resaved.pdf",
      pdf_bytes(lambda c: draw_certificate(c), title="Certificate (re-export)", producer="ReportLab PDF Library"),
      "genuine", "Same document re-exported with different metadata: NOT an independent reference")
write("R02_ref_same_type_other_holder.pdf",
      pdf_bytes(lambda c: draw_certificate(c, name="Sanjay Verma", reg_id=valid_id12("52810736194"), issue="02/06/2023",
                                           expiry="01/06/2028"), producer="ReportLab PDF Library"), "genuine",
      "Same-type certificate of a different holder")
write("R03_ref_fee_receipt.pdf", pdf_bytes(lambda c: (c.setFont("Helvetica", 12),
      c.drawString(70, 780, "FEE RECEIPT"), c.drawString(70, 750, "Receipt No: RCP-77881"),
      c.drawString(70, 730, "Received with thanks from: Jane Doe"), c.drawString(70, 710, "Amount Paid: INR 45,000"),
      c.drawString(70, 690, "Mode of Payment: Online"), c.drawString(70, 670, "Date: 15/06/2023"))), "genuine",
      "Different doc type (fee receipt) for reference-mismatch test")

# ================================================================= INVALID INPUTS
write("X01_corrupted_truncated.pdf", cert[: len(cert) // 3], "invalid", "PDF truncated to one third")
png = (OUT / "G03_marksheet.png").read_bytes()
write("X02_corrupted_garbage.png", png[:200] + bytes(rnd.getrandbits(8) for _ in range(5000)), "invalid", "Valid PNG header then random bytes")
write("X03_renamed_text.pdf", b"This is just a plain text file renamed to .pdf. Name: Test\n" * 5, "invalid", "txt content with .pdf extension")
write("X04_plain.txt", b"hello world, this is a text file", "invalid", "Unsupported extension")
write("X05_empty.pdf", b"", "invalid", "Zero byte file")
write("X06_corrupt.docx", b"PK\x03\x04" + bytes(rnd.getrandbits(8) for _ in range(3000)), "invalid", "Zip magic then garbage")
write("X07_exe_as_png.png", b"MZ" + b"\x90" * 500, "invalid", "PE header with .png extension")
write("X08_blank_page.png", (lambda i: (lambda b: (i.save(b, "PNG"), b.getvalue())[1])(io.BytesIO()))(Image.new("RGB", (1240, 1754), "white")),
      "genuine", "Completely blank page (nothing to analyse)")
write("X09_photo_no_text.jpg", (lambda i: (lambda b: (i.save(b, "JPEG"), b.getvalue())[1])(io.BytesIO()))(
    Image.fromarray((np.random.rand(900, 900, 3) * 255).astype(np.uint8))), "genuine", "Random-noise 'photo' without text")

(OUT / "manifest.json").write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
print(f"wrote {len(MANIFEST)} fixtures to {OUT}")
print("GOOD_ID", GOOD_ID, "BAD_ID", BAD_ID)
