"""Generator for synthetic document fixtures for the Authenticity Validator test suite.
NO real personal data is included. All names, IDs, dates, and institutions are synthetic.
"""
import io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import docx

from app.checks.checksums import generate_verhoeff_check_digit

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def get_valid_synthetic_id() -> str:
    """Generate a synthetic 12-digit ID with valid Verhoeff check digit in Aadhaar 4-4-4 format."""
    base = "99998888777"
    check = generate_verhoeff_check_digit(base)
    raw = f"{base}{check}"
    return f"{raw[:4]} {raw[4:8]} {raw[8:]}"


def get_invalid_synthetic_id() -> str:
    """Generate a synthetic 12-digit ID with invalid Verhoeff check digit in Aadhaar 4-4-4 format."""
    base = "99998888777"
    check = generate_verhoeff_check_digit(base)
    wrong_check = (check + 1) % 10
    raw = f"{base}{wrong_check}"
    return f"{raw[:4]} {raw[4:8]} {raw[8:]}"


# 1. Genuine Documents
def create_genuine_certificate_pdf() -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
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


def create_genuine_marksheet_image() -> bytes:
    img = Image.new("RGB", (900, 700), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 880, 680], outline=(15, 23, 42), width=3)
    draw.text((60, 50), "STATE BOARD OF SECONDARY EDUCATION", fill=(15, 23, 42))
    draw.text((60, 90), "STATEMENT OF MARKS - HIGHER SECONDARY EXAMINATION", fill=(15, 23, 42))
    draw.text((60, 140), "Candidate Name: Alex Synthetic", fill=(30, 41, 59))
    draw.text((60, 170), f"Registration No: {get_valid_synthetic_id()}", fill=(30, 41, 59))
    draw.text((60, 200), "Date of Birth: 15/04/2004", fill=(30, 41, 59))
    draw.text((60, 230), "Issue Date: 10/06/2022", fill=(30, 41, 59))

    # Mark table
    draw.line([(60, 270), (840, 270)], fill=(100, 100, 100), width=1)
    draw.text((60, 280), "Mathematics                 85 / 100", fill=(30, 41, 59))
    draw.text((60, 310), "Physics                     90 / 100", fill=(30, 41, 59))
    draw.text((60, 340), "Chemistry                   75 / 100", fill=(30, 41, 59))
    draw.text((60, 370), "English                     80 / 100", fill=(30, 41, 59))
    draw.line([(60, 410), (840, 410)], fill=(100, 100, 100), width=1)
    draw.text((60, 420), "Grand Total                330 / 400", fill=(15, 23, 42))
    draw.text((60, 450), "Percentage: 82.5%", fill=(15, 23, 42))
    draw.text((60, 480), "Result: PASS WITH DISTINCTION", fill=(15, 23, 42))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def create_genuine_docx() -> bytes:
    doc = docx.Document()
    doc.add_heading("GLOBAL LOGISTICS CORP", 0)
    p = doc.add_paragraph("TO WHOM IT MAY CONCERN\n\n")
    p.add_run(
        "This is to certify that John Synthetic Doe was employed as a Senior Software Engineer from "
        "01/01/2020 to 31/12/2023. His conduct was exemplary throughout his tenure."
    )
    doc.add_paragraph(f"Employee ID: {get_valid_synthetic_id()}")
    doc.add_paragraph("Issue Date: 05/01/2024")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# 2. Multilingual OCR Documents (Hindi & Marathi)
def _get_devanagari_font(size: int = 24) -> ImageFont.ImageFont:
    """Load a proper Devanagari font (e.g. Nirmala.ttc on Windows) if available."""
    candidates = [
        "C:\\Windows\\Fonts\\Nirmala.ttc",
        "C:\\Windows\\Fonts\\nirmala.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def create_hindi_certificate_image() -> bytes:
    img = Image.new("RGB", (1000, 650), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font_title = _get_devanagari_font(30)
    font_body = _get_devanagari_font(24)

    draw.rectangle([20, 20, 980, 630], outline=(15, 23, 42), width=3)
    draw.text((60, 60), "केन्द्रीय माध्यमिक शिक्षा बोर्ड", font=font_title, fill=(15, 23, 42))
    draw.text((60, 120), "अंक विवरणिका एवं प्रमाण पत्र (Certificate)", font=font_body, fill=(15, 23, 42))
    draw.text((60, 180), "अभ्यर्थी का नाम: राहुल शर्मा", font=font_body, fill=(30, 41, 59))
    draw.text((60, 230), f"अनुक्रमांक: {get_valid_synthetic_id()}", font=font_body, fill=(30, 41, 59))
    draw.text((60, 280), "जन्म तिथि: 12/05/2003", font=font_body, fill=(30, 41, 59))
    draw.text((60, 330), "जारी दिनांक: 20/06/2021", font=font_body, fill=(30, 41, 59))
    draw.text((60, 390), "परिणाम: उत्तीर्ण (PASS)", font=font_body, fill=(15, 23, 42))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def create_marathi_marksheet_image() -> bytes:
    img = Image.new("RGB", (1000, 700), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font_title = _get_devanagari_font(28)
    font_body = _get_devanagari_font(22)

    draw.rectangle([20, 20, 980, 680], outline=(15, 23, 42), width=3)
    draw.text((60, 60), "महाराष्ट्र राज्य माध्यमिक व उच्च माध्यमिक शिक्षण मंडळ", font=font_title, fill=(15, 23, 42))
    draw.text((60, 120), "माध्यमिक शालान्त प्रमाणपत्र परीक्षा - गुणपत्रक", font=font_title, fill=(15, 23, 42))
    draw.text((60, 180), "विद्यार्थ्याचे नाव: अमित देशमुख", font=font_body, fill=(30, 41, 59))
    draw.text((60, 230), f"नोंदणी क्रमांक: {get_valid_synthetic_id()}", font=font_body, fill=(30, 41, 59))
    draw.text((60, 280), "जन्म तारीख: 18/08/2004", font=font_body, fill=(30, 41, 59))
    draw.text((60, 330), "दिनांक: 15/07/2022", font=font_body, fill=(30, 41, 59))
    draw.text((60, 390), "एकूण गुण: 420 / 500", font=font_body, fill=(15, 23, 42))
    draw.text((60, 440), "टक्केवारी: 84.00%", font=font_body, fill=(15, 23, 42))
    draw.text((60, 490), "निकाल: उत्तीर्ण", font=font_body, fill=(15, 23, 42))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# 3. Reference Samples (for testing comparison)
def create_fee_receipt_pdf() -> bytes:
    """Different document type: Fee Receipt."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(100, 720, "METROPOLIS INSTITUTE OF TECHNOLOGY")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(200, 680, "FEE RECEIPT")
    c.setFont("Helvetica", 11)
    c.drawString(100, 620, "Receipt No: RCP-2023-99481")
    c.drawString(100, 590, "Received with thanks from: Jane Doe")
    c.drawString(100, 560, "Amount Received: INR 45,000")
    c.drawString(100, 530, "Payment Mode: Online NetBanking")
    c.drawString(100, 500, "Date: 15/06/2023")
    c.save()
    return buffer.getvalue()


def create_same_type_matching_reference_pdf() -> bytes:
    """Same type (certificate) matching layout and structure."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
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
    # Independent specimen: deliberately NOT byte-identical to the genuine certificate (previously the only
    # difference was ReportLab's 1-second timestamp, so ~20% of runs produced identical bytes -> identical_file).
    # The footer/title do not change any compared field, so the documents remain the same type and layout.
    c.setTitle("Specimen reference copy")
    c.setFont("Helvetica", 8)
    c.drawString(100, 60, "Specimen copy issued for reference purposes.")
    c.save()
    return buffer.getvalue()


def create_same_type_differing_fields_reference_pdf() -> bytes:
    """Same type (certificate) with differing name, ID, and dates."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(100, 720, "METROPOLIS INSTITUTE OF TECHNOLOGY")
    c.setFont("Helvetica", 14)
    c.drawString(160, 680, "CERTIFICATE OF ACHIEVEMENT")
    c.setFont("Helvetica", 11)
    c.drawString(100, 620, "This is to certify that synthetic student Arthur Pendelton")
    c.drawString(100, 600, "has completed all degree requirements with distinction.")
    other_valid_id = "888877776664"
    c.drawString(100, 560, f"Registration ID: {other_valid_id}")
    c.drawString(100, 530, "Issue Date: 20/08/2022")
    c.drawString(100, 500, "Expiry Date: 20/08/2027")
    c.drawString(100, 440, "Authorized Signatory: Dr. Robert Vance, Dean")
    c.save()
    return buffer.getvalue()


# 4. Tampered Variants
def create_tampered_number_image() -> bytes:
    """Tamper variant (1): Corrupted checksum number in marksheet image."""
    img = Image.new("RGB", (900, 700), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 880, 680], outline=(15, 23, 42), width=3)
    draw.text((60, 50), "STATE BOARD OF SECONDARY EDUCATION", fill=(15, 23, 42))
    draw.text((60, 90), "STATEMENT OF MARKS - HIGHER SECONDARY EXAMINATION", fill=(15, 23, 42))
    draw.text((60, 140), "Candidate Name: Alex Synthetic", fill=(30, 41, 59))
    # Corrupted 12-digit ID with invalid Verhoeff check digit!
    draw.text((60, 170), f"Registration ID: {get_invalid_synthetic_id()}", fill=(30, 41, 59))
    draw.text((60, 200), "Date of Birth: 15/04/2004", fill=(30, 41, 59))
    draw.text((60, 230), "Issue Date: 10/06/2022", fill=(30, 41, 59))
    draw.text((60, 280), "Mathematics                 85 / 100", fill=(30, 41, 59))
    draw.text((60, 310), "Grand Total                330 / 400", fill=(15, 23, 42))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def create_tampered_font_name_image() -> bytes:
    """Tamper variant (2): Name replaced with different font size/stroke weight."""
    img = Image.new("RGB", (900, 600), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 880, 580], outline=(15, 23, 42), width=3)
    draw.text((60, 60), "OFFICIAL SYNTHETIC TRANSCRIPT", fill=(15, 23, 42))
    # Candidate Name label drawn in normal stroke, value drawn with heavy bold multi-draw
    draw.text((60, 130), "Candidate Name: ", fill=(30, 41, 59))
    # Simulate spliced / heavy text
    for dx in range(-2, 3):
        for dy in range(-2, 3):
            draw.text((220 + dx, 130 + dy), "FORGED BOLD NAME", fill=(0, 0, 0))
    draw.text((60, 180), f"Registration No: {get_valid_synthetic_id()}", fill=(30, 41, 59))
    draw.text((60, 220), "Issue Date: 10/06/2022", fill=(30, 41, 59))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def create_tampered_copypaste_image() -> bytes:
    """Tamper variant (3): Region copy-pasted over another (clone stamp)."""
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


def create_tampered_pdf_text_layer() -> bytes:
    """Tamper variant (4): PDF whose text layer was edited to have invalid checksum."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(100, 720, "METROPOLIS INSTITUTE OF TECHNOLOGY")
    c.setFont("Helvetica", 14)
    c.drawString(160, 680, "CERTIFICATE OF ACHIEVEMENT")
    c.setFont("Helvetica", 11)
    c.drawString(100, 620, "This is to certify that synthetic student Jane Doe")
    # Corrupted check digit
    c.drawString(100, 560, f"Registration ID: {get_invalid_synthetic_id()}")
    c.drawString(100, 530, "Issue Date: 15/06/2023")
    c.drawString(100, 500, "Expiry Date: 15/06/2028")
    c.save()
    return buffer.getvalue()


def create_tampered_dates_pdf() -> bytes:
    """Tamper variant (5): Document with impossible dates (issue before birth, future date)."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter, pageCompression=0)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(100, 720, "METROPOLIS INSTITUTE OF TECHNOLOGY")
    c.setFont("Helvetica", 14)
    c.drawString(160, 680, "CERTIFICATE OF ACHIEVEMENT")
    c.setFont("Helvetica", 11)
    c.drawString(100, 620, "This is to certify that synthetic student Jane Doe")
    c.drawString(100, 580, f"Registration ID: {get_valid_synthetic_id()}")
    # Issue date 10/01/2010 occurs BEFORE Date of Birth 15/05/2015!
    c.drawString(100, 540, "Date of Birth: 15/05/2015")
    c.drawString(100, 500, "Issue Date: 10/01/2010")
    c.drawString(100, 460, "Expiry Date: 10/01/2008")  # Also expiry before issue
    c.save()
    return buffer.getvalue()


def write_all_fixtures() -> None:
    """Generate and write all fixtures to tests/fixtures/ directory."""
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    (FIXTURES_DIR / "genuine_certificate.pdf").write_bytes(create_genuine_certificate_pdf())
    (FIXTURES_DIR / "genuine_marksheet.png").write_bytes(create_genuine_marksheet_image())
    (FIXTURES_DIR / "genuine_experience.docx").write_bytes(create_genuine_docx())
    (FIXTURES_DIR / "hindi_certificate.png").write_bytes(create_hindi_certificate_image())
    (FIXTURES_DIR / "marathi_marksheet.png").write_bytes(create_marathi_marksheet_image())
    (FIXTURES_DIR / "fee_receipt.pdf").write_bytes(create_fee_receipt_pdf())
    (FIXTURES_DIR / "reference_matching.pdf").write_bytes(create_same_type_matching_reference_pdf())
    (FIXTURES_DIR / "reference_differing.pdf").write_bytes(create_same_type_differing_fields_reference_pdf())
    (FIXTURES_DIR / "tampered_number.png").write_bytes(create_tampered_number_image())
    (FIXTURES_DIR / "tampered_font.png").write_bytes(create_tampered_font_name_image())
    (FIXTURES_DIR / "tampered_copypaste.png").write_bytes(create_tampered_copypaste_image())
    (FIXTURES_DIR / "tampered_text_layer.pdf").write_bytes(create_tampered_pdf_text_layer())
    (FIXTURES_DIR / "tampered_dates.pdf").write_bytes(create_tampered_dates_pdf())


if __name__ == "__main__":
    write_all_fixtures()
    print("All fixtures written to tests/fixtures/")
