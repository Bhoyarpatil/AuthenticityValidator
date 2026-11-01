"""Report generation package."""
from app.report.json_report import generate_json_report
from app.report.pdf_report import generate_pdf_report

__all__ = ["generate_json_report", "generate_pdf_report"]

