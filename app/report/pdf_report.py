"""Tamper-evident PDF verification report generation via ReportLab (R2, C4)."""
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.schemas import RiskLevel, VerificationResult


def generate_pdf_report(result: VerificationResult) -> bytes:
    """Generate a clean, professional PDF report for a VerificationResult."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40,
    )
    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#0f172a"),
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=colors.HexColor("#475569"),
    )
    section_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=16,
        textColor=colors.HexColor("#1e293b"),
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "BodyDark",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#334155"),
    )
    small_mono = ParagraphStyle(
        "MonoStyle",
        parent=styles["Normal"],
        fontName="Courier",
        fontSize=7,
        leading=9,
        textColor=colors.HexColor("#475569"),
    )

    story = []

    # 1. Header
    story.append(Paragraph("AUTHENTICITY VALIDATOR &bull; ASSESSMENT REPORT", title_style))
    story.append(Paragraph(f"Verification ID: {result.verification_id} &bull; Generated: {result.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}", subtitle_style))
    story.append(Spacer(1, 10))
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#cbd5e1"), spaceAfter=12))

    # 2. Executive Assessment Summary Box
    risk_colors = {
        RiskLevel.LOW: colors.HexColor("#10b981"),
        RiskLevel.MEDIUM: colors.HexColor("#f59e0b"),
        RiskLevel.HIGH: colors.HexColor("#ef4444"),
        RiskLevel.UNVERIFIABLE: colors.HexColor("#6b7280"),
    }
    badge_bg = risk_colors.get(result.risk_level, colors.HexColor("#6b7280"))

    summary_data = [
        [
            Paragraph(f"<b>RISK LEVEL:</b> {result.risk_level.value}", ParagraphStyle("W1", parent=body_style, textColor=colors.white, fontName="Helvetica-Bold", fontSize=12)),
            Paragraph(f"<b>TRUST LADDER:</b> Level {result.trust_level.value}", ParagraphStyle("W2", parent=body_style, textColor=colors.white, fontName="Helvetica-Bold", fontSize=12)),
            Paragraph(f"<b>CONFIDENCE:</b> {result.confidence * 100:.0f}%", ParagraphStyle("W3", parent=body_style, textColor=colors.white, fontName="Helvetica-Bold", fontSize=12)),
        ]
    ]
    summary_table = Table(summary_data, colWidths=[175, 175, 180])
    summary_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), badge_bg),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ("ROUNDEDCORNERS", [4, 4, 4, 4]),
        ])
    )
    story.append(summary_table)
    story.append(Spacer(1, 10))

    # Explanation paragraph
    story.append(Paragraph(f"<b>Assessment:</b> {result.explanation}", body_style))
    story.append(Paragraph(f"<b>Trust Justification:</b> {result.highest_trust_achieved_reason}", body_style))
    story.append(Spacer(1, 10))

    # 3. Document Metadata Table
    story.append(Paragraph("Document Information", section_style))
    meta = result.document_metadata
    meta_data = [
        [Paragraph("<b>Filename:</b>", body_style), Paragraph(meta.filename, body_style),
         Paragraph("<b>Pages:</b>", body_style), Paragraph(str(meta.page_count), body_style)],
        [Paragraph("<b>MIME Type:</b>", body_style), Paragraph(meta.mime_type, body_style),
         Paragraph("<b>File Size:</b>", body_style), Paragraph(f"{meta.file_size_bytes:,} bytes", body_style)],
        [Paragraph("<b>SHA-256 Digest:</b>", body_style), Paragraph(meta.sha256, small_mono), "", ""],
    ]
    meta_table = Table(meta_data, colWidths=[90, 180, 80, 180])
    meta_table.setStyle(
        TableStyle([
            ("SPAN", (1, 2), (3, 2)),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ])
    )
    story.append(meta_table)
    story.append(Spacer(1, 12))

    # 4. Granular Findings Table
    story.append(Paragraph(f"Forensic Findings ({len(result.findings)})", section_style))
    if result.findings:
        {
            "HIGH": colors.HexColor("#fee2e2"),
            "MEDIUM": colors.HexColor("#fef3c7"),
            "LOW": colors.HexColor("#ecfdf5"),
            "INFO": colors.HexColor("#f1f5f9"),
        }
        findings_rows = [
            [
                Paragraph("<b>Severity</b>", body_style),
                Paragraph("<b>Finding Title & Evidence</b>", body_style),
                Paragraph("<b>Source</b>", body_style),
                Paragraph("<b>Page</b>", body_style),
            ]
        ]
        for f in result.findings[:15]:  # Limit top 15 for PDF layout
            findings_rows.append([
                Paragraph(f"<b>{f.severity.value}</b>", ParagraphStyle("Sev", parent=body_style, textColor=colors.HexColor("#0f172a"))),
                Paragraph(f"<b>{f.title}</b><br/>{f.evidence}", body_style),
                Paragraph(f.source, body_style),
                Paragraph(str(f.page or "N/A"), body_style),
            ])
        f_table = Table(findings_rows, colWidths=[70, 310, 110, 40])
        f_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        story.append(f_table)
    else:
        story.append(Paragraph("No forensic anomalies detected.", body_style))

    story.append(Spacer(1, 12))

    # 5. Confidence Boosters (C2)
    if result.confidence_boosters:
        story.append(Paragraph("Confidence Boosters (Steps to Elevate Trust)", section_style))
        booster_rows = [
            [Paragraph("<b>Target Level</b>", body_style), Paragraph("<b>Recommended Action</b>", body_style), Paragraph("<b>Benefit</b>", body_style)]
        ]
        for b in result.confidence_boosters[:4]:
            booster_rows.append([
                Paragraph(f"<b>Level {b.target_trust_level.value}</b>", body_style),
                Paragraph(b.recommendation, body_style),
                Paragraph(b.benefit, body_style),
            ])
        b_table = Table(booster_rows, colWidths=[80, 260, 190])
        b_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        story.append(b_table)
        story.append(Spacer(1, 12))

    # 6. Evidence Passport Cryptographic Attestation (C4)
    if result.passport:
        story.append(Paragraph("Evidence Passport Cryptographic Attestation", section_style))
        pass_data = [
            [Paragraph("<b>Document SHA-256:</b>", body_style), Paragraph(result.passport.document_sha256, small_mono)],
            [Paragraph("<b>Report SHA-256:</b>", body_style), Paragraph(result.passport.report_sha256, small_mono)],
            [Paragraph("<b>Ed25519 Signature:</b>", body_style), Paragraph(result.passport.signature_ed25519[:64] + "...", small_mono)],
            [Paragraph("<b>Issuer Public Key:</b>", body_style), Paragraph(result.passport.public_key_hex, small_mono)],
        ]
        p_table = Table(pass_data, colWidths=[120, 410])
        p_table.setStyle(
            TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ])
        )
        story.append(p_table)

    # Build PDF
    doc.build(story)
    return buffer.getvalue()
