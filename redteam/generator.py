"""Synthetic document generation for genuine samples and 6 tamper variants (C7)."""
import io
from pathlib import Path

import docx
from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from app.checks.checksums import generate_verhoeff_check_digit


def get_valid_synthetic_id() -> str:
    """Generate an obviously synthetic 12-digit ID that satisfies the Verhoeff checksum in 4-4-4 format."""
    base = "99998888777"
    check = generate_verhoeff_check_digit(base)
    raw = f"{base}{check}"
    return f"{raw[:4]} {raw[4:8]} {raw[8:]}"


def generate_synthetic_genuine_pdf() -> bytes:
    """Generate a clean, valid synthetic graduation certificate PDF without stream compression."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)

    # Title & Header
    c.setFont("Helvetica-Bold", 18)
    c.drawString(100, 720, "METROPOLIS INSTITUTE OF TECHNOLOGY")
    c.setFont("Helvetica", 14)
    c.drawString(160, 680, "CERTIFICATE OF ACHIEVEMENT")

    c.setFont("Helvetica", 11)
    c.drawString(100, 620, "This is to certify that synthetic student Jane Doe")
    c.drawString(100, 600, "has completed all degree requirements with distinction.")

    valid_id = get_valid_synthetic_id()
    c.drawString(100, 560, f"Registration ID: {valid_id}")
    c.drawString(100, 530, "Issue Date: 15/06/2023")
    c.drawString(100, 500, "Expiry Date: 15/06/2028")

    c.drawString(100, 440, "Authorized Signatory: Dr. Robert Vance, Dean")
    c.save()
    return buffer.getvalue()


def generate_synthetic_genuine_image() -> bytes:
    """Generate a synthetic invoice/certificate image with clean typography and valid checksum."""
    img = Image.new("RGB", (800, 600), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Clean borders and typography
    draw.rectangle([20, 20, 780, 580], outline=(15, 23, 42), width=2)
    draw.text((60, 60), "OFFICIAL SYNTHETIC TRANSCRIPT", fill=(15, 23, 42))
    draw.text((60, 120), "Student: Alice Synthetic", fill=(30, 41, 59))
    draw.text((60, 160), f"ID No: {get_valid_synthetic_id()}", fill=(30, 41, 59))
    draw.text((60, 200), "Date of Issue: 10/01/2024", fill=(30, 41, 59))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_synthetic_genuine_docx() -> bytes:
    """Generate a clean synthetic experience letter in DOCX format."""
    doc = docx.Document()
    doc.add_heading("GLOBAL LOGISTICS CORP", 0)
    p = doc.add_paragraph("TO WHOM IT MAY CONCERN\n\n")
    p.add_run(
        "This is to certify that John Doe was employed as a Software Engineer from "
        "01/01/2020 to 31/12/2023. His conduct was exemplary."
    )
    doc.add_paragraph(f"Employee ID: {get_valid_synthetic_id()}")
    doc.add_paragraph("Issue Date: 05/01/2024")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# =========================================================================
# Programmatically Tampered Variants (6 Types)
# =========================================================================

def generate_tampered_text_edit() -> bytes:
    """Tamper variant 1: Alter text with an invalid/corrupted Verhoeff checksum ID."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(100, 720, "METROPOLIS INSTITUTE OF TECHNOLOGY")
    c.setFont("Helvetica", 14)
    c.drawString(160, 680, "CERTIFICATE OF ACHIEVEMENT")
    c.setFont("Helvetica", 11)
    c.drawString(100, 620, "This is to certify that synthetic student Jane Doe")
    # Intentional Verhoeff check-digit corruption in 4-4-4 Aadhaar format
    c.drawString(100, 560, "Registration ID: 9999 8888 7771")  # Corrupted check digit
    c.drawString(100, 530, "Issue Date: 15/06/2023")
    c.drawString(100, 500, "Expiry Date: 15/06/2028")
    c.save()
    return buffer.getvalue()


def generate_tampered_date_change() -> bytes:
    """Tamper variant 2: Create chronological date paradox (Expiry precedes Issue)."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(100, 720, "METROPOLIS INSTITUTE OF TECHNOLOGY")
    c.setFont("Helvetica", 11)
    c.drawString(100, 620, "This is to certify that synthetic student Jane Doe")
    c.drawString(100, 560, f"Registration ID: {get_valid_synthetic_id()}")
    # Chronological paradox: Expiry 2018 precedes Issue 2023
    c.drawString(100, 530, "Issue Date: 15/06/2023")
    c.drawString(100, 500, "Expiry Date: 15/06/2018")
    c.save()
    return buffer.getvalue()


def generate_tampered_metadata(genuine_pdf_bytes: bytes) -> bytes:
    """Tamper variant 3: Inject suspicious online editor metadata and inverted timestamps."""
    import pypdf

    writer = pypdf.PdfWriter()
    reader = pypdf.PdfReader(io.BytesIO(genuine_pdf_bytes))
    writer.append(reader)
    writer.add_metadata({
        "/Producer": "Sejda PDF Desktop 7.0",
        "/CreationDate": "D:20240101120000",
        "/ModDate": "D:20200101120000",
    })
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def generate_tampered_copy_move() -> bytes:
    """Tamper variant 4: Clone high-texture graphical stamp block across image coordinates."""
    img = Image.new("RGB", (800, 600), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((60, 60), "OFFICIAL SYNTHETIC TRANSCRIPT", fill=(15, 23, 42))

    # Create a textured circular seal badge
    stamp = Image.new("RGB", (80, 80), color=(255, 255, 255))
    s_draw = ImageDraw.Draw(stamp)
    s_draw.ellipse([5, 5, 75, 75], outline=(220, 38, 38), width=3)
    s_draw.rectangle([15, 30, 65, 50], fill=(220, 38, 38))
    s_draw.text((20, 35), "VERIFIED", fill=(255, 255, 255))

    # Paste stamp at two distinct locations (cloned patch)
    img.paste(stamp, (100, 350))
    img.paste(stamp, (550, 350))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_tampered_post_sign_resave(genuine_pdf_bytes: bytes) -> bytes:
    """Tamper variant 5: PDF incremental update altering text post-signature."""
    # Append mock signature dictionary in revision 1
    rev1 = (
        genuine_pdf_bytes +
        b"\n20 0 obj\n<< /Type /Sig /ByteRange [0 500 600 200] /Filter /Adobe.PPKLite >>\nendobj\n"
        b"%%EOF\n"
    )
    # Append incremental revision 2 with modified text
    rev2 = (
        rev1 +
        b"\n30 0 obj\n<< /Length 50 >>\nstream\nBT /F1 12 Tf (TAMPERED: Post-Signature Alteration) Tj ET\nendstream\nendobj\n"
        b"%%EOF\n"
    )
    return rev2


def generate_tampered_font_swap() -> bytes:
    """Tamper variant 6: Excessive mismatched font mixing in short document."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
    fonts = [
        "Helvetica",
        "Times-Roman",
        "Courier",
        "Helvetica-Bold",
        "Times-Bold",
        "Courier-Bold",
        "Helvetica-Oblique",
    ]

    c.drawString(100, 720, "EXCESSIVE FONT SWAP SAMPLE")
    y = 660
    for idx, f in enumerate(fonts):
        c.setFont(f, 12)
        c.drawString(100, y, f"Line {idx+1} rendered using font family {f}")
        y -= 35

    c.save()
    return buffer.getvalue()


def generate_full_test_dataset(output_dir: Path) -> dict[str, Path]:
    """Generate and write all genuine and tampered synthetic documents to disk."""
    output_dir.mkdir(parents=True, exist_ok=True)
    files = {}

    # Genuine
    gen_pdf = generate_synthetic_genuine_pdf()
    p1 = output_dir / "genuine_certificate.pdf"
    p1.write_bytes(gen_pdf)
    files["genuine_pdf"] = p1

    gen_img = generate_synthetic_genuine_image()
    p2 = output_dir / "genuine_invoice.png"
    p2.write_bytes(gen_img)
    files["genuine_image"] = p2

    gen_docx = generate_synthetic_genuine_docx()
    p3 = output_dir / "genuine_letter.docx"
    p3.write_bytes(gen_docx)
    files["genuine_docx"] = p3

    # Tampered
    p4 = output_dir / "tampered_text_edit.pdf"
    p4.write_bytes(generate_tampered_text_edit())
    files["tampered_text_edit"] = p4

    p5 = output_dir / "tampered_date_change.pdf"
    p5.write_bytes(generate_tampered_date_change())
    files["tampered_date_change"] = p5

    p6 = output_dir / "tampered_metadata.pdf"
    p6.write_bytes(generate_tampered_metadata(gen_pdf))
    files["tampered_metadata"] = p6

    p7 = output_dir / "tampered_copy_move.png"
    p7.write_bytes(generate_tampered_copy_move())
    files["tampered_copy_move"] = p7

    p8 = output_dir / "tampered_post_sign_resave.pdf"
    p8.write_bytes(generate_tampered_post_sign_resave(gen_pdf))
    files["tampered_post_sign_resave"] = p8

    p9 = output_dir / "tampered_font_swap.pdf"
    p9.write_bytes(generate_tampered_font_swap())
    files["tampered_font_swap"] = p9

    return files
