"""Catalog of GENUINE variety fixtures (Phase 2) and TAMPER variants (Phase 3). All built by code, deterministically."""
from __future__ import annotations

from typing import Callable

from tests import fixture_lib as fl

# name -> (filename, mime, builder)
Builder = Callable[[], bytes]
PDF = "application/pdf"
PNG = "image/png"
JPG = "image/jpeg"


def _ms(**kw) -> list[str]:
    return fl.marksheet_lines(**kw)


def _hindi_lines(pct: str = "78.33", total: int = 235, obt=((78, "हिंदी"), (85, "गणित"), (72, "विज्ञान")), mx: int = 300):
    lines = ["माध्यमिक शिक्षा बोर्ड", "गुणपत्रिका", "", "नाम: राहुल शर्मा", "जन्म तिथि: 12/08/2006"]
    for m, s in obt:
        lines.append(f"{s} {m} 100")
    lines += [f"कुल {total} {mx}", f"प्रतिशत: {pct}", "दिनांक: 20/06/2022"]
    return lines


def _marathi_lines():
    return ["महाराष्ट्र राज्य माध्यमिक शिक्षण मंडळ", "गुणपत्रक", "", "विद्यार्थ्याचे नाव: प्रिया नायर",
            "जन्म दिनांक: 12/08/2006", "मराठी 78 100", "गणित 85 100", "विज्ञान 72 100",
            "एकूण 235 300", "टक्केवारी: 78.33", "दिनांक: 20/06/2022"]


GENUINE: dict[str, tuple[str, str, Builder]] = {
    # ---- different PDF producers
    "pdf_reportlab": ("pdf_reportlab.pdf", PDF, lambda: fl.make_pdf(_ms())),
    "pdf_libreoffice": ("pdf_libreoffice.pdf", PDF, lambda: fl.make_pdf(
        _ms(name="Anita Joshi"), producer="LibreOffice 7.5", creator="Writer", trailer_id="differ")),
    "pdf_word": ("pdf_word.pdf", PDF, lambda: fl.make_pdf(
        _ms(name="Vikram Rao"), producer="Microsoft\u00ae Word for Microsoft 365",
        creator="Microsoft\u00ae Word for Microsoft 365", author="Registrar Office", trailer_id="differ")),
    "pdf_browser_print": ("pdf_browser_print.pdf", PDF, lambda: fl.make_pdf(
        _ms(name="Sana Khan"), producer="Skia/PDF m118", creator="Mozilla/5.0 Chrome/118", trailer_id="same")),
    "pdf_trailer_id_differs": ("pdf_trailer_id_differs.pdf", PDF, lambda: fl.make_pdf(
        _ms(name="Neha Iyer"), trailer_id="differ")),
    "pdf_no_trailer_id": ("pdf_no_trailer_id.pdf", PDF, lambda: fl.make_pdf(_ms(name="Arjun Das"), trailer_id="none")),
    "pdf_single_incremental_save": ("pdf_single_incremental_save.pdf", PDF, lambda: fl.append_incremental_update(
        fl.make_pdf(_ms(name="Meera Pillai")))),
    # ---- scans / photos
    "scan_noise_rotated_jpg": ("scan_noise_rotated.jpg", JPG, lambda: fl.to_jpeg(
        fl.scanify(fl.marksheet_image(), angle=1.4, noise_sigma=7.0), quality=82)),
    "scan_noise_rotated_png": ("scan_noise_rotated.png", PNG, lambda: fl.to_png(
        fl.scanify(fl.marksheet_image(name="Kiran Patil"), angle=-0.9, noise_sigma=5.0, seed=21))),
    "phone_photo_exif_jpg": ("phone_photo_exif.jpg", JPG, lambda: fl.to_jpeg(
        fl.phone_photo(fl.marksheet_image(name="Ravi Shah")), quality=85, exif=fl.PHONE_EXIF)),
    "phone_photo_noexif_jpg": ("phone_photo_noexif.jpg", JPG, lambda: fl.to_jpeg(
        fl.phone_photo(fl.marksheet_image(name="Divya Menon"), seed=9), quality=85)),
    # ---- Indic
    "hindi_png": ("hindi.png", PNG, lambda: fl.to_png(fl.render_text_image(_hindi_lines(), deva=True, font_px=34))),
    "marathi_jpg": ("marathi.jpg", JPG, lambda: fl.to_jpeg(fl.scanify(
        fl.render_text_image(_marathi_lines(), deva=True, font_px=34), angle=0.7, noise_sigma=4.0), quality=88)),
    # ---- percentage rounding variants (computed 76.40)
    "pct_76_4": ("pct_76_4.pdf", PDF, lambda: fl.make_pdf(_ms(pct="76.4"))),
    "pct_76_40": ("pct_76_40.pdf", PDF, lambda: fl.make_pdf(_ms(pct="76.40"))),
    "pct_76_41": ("pct_76_41.pdf", PDF, lambda: fl.make_pdf(_ms(pct="76.41"))),
    # ---- numbers
    "invoice_many_numbers": ("invoice_many_numbers.pdf", PDF, fl.invoice_pdf),
    "twelve_digit_order_id": ("twelve_digit_order_id.pdf", PDF, lambda: fl.twelve_digit_non_aadhaar_pdf("order")),
    "twelve_digit_phone_code": ("twelve_digit_phone_code.pdf", PDF, lambda: fl.twelve_digit_non_aadhaar_pdf("phone")),
    "twelve_digit_enrollment": ("twelve_digit_enrollment.pdf", PDF, lambda: fl.twelve_digit_non_aadhaar_pdf("enroll")),
    # ---- legitimate visual repetition
    "repeated_logo_letterhead": ("repeated_logo_letterhead.png", PNG, lambda: fl.to_png(
        fl.render_text_image(_ms(name="Leela Nambiar"), logo_repeats=4))),
    "table_borders_blank_rows": ("table_borders_blank_rows.png", PNG, lambda: fl.to_png(
        fl.render_text_image(_ms(name="Omkar Gupta")[:14], table_borders=True, blank_rows=6))),
}

