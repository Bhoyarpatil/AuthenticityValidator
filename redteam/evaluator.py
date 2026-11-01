"""Red-team benchmark evaluation runner and measurement summary table (C7)."""
import tempfile
from pathlib import Path
from typing import Any

from app.api.verify import verify_bundle
from app.core.ingest import ingest_document
from app.models.schemas import RiskLevel, Severity
from redteam.generator import generate_full_test_dataset


def evaluate_dataset() -> dict[str, Any]:
    """Execute complete red-team evaluation against synthetic genuine and tampered documents."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        dataset = generate_full_test_dataset(tmp_path)

        genuine_results = []
        tampered_results = []

        # 1. Evaluate Genuine Samples
        genuine_keys = ["genuine_pdf", "genuine_image", "genuine_docx"]
        for key in genuine_keys:
            file_path = dataset[key]
            raw_bytes = file_path.read_bytes()
            ext = file_path.suffix.lower()
            mime = "application/pdf" if ext == ".pdf" else "image/png" if ext == ".png" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

            bundle = ingest_document(raw_bytes, file_path.name, ext, mime, file_path)
            res = verify_bundle(bundle)
            genuine_results.append({
                "sample": key,
                "risk": res.risk_level.value,
                "trust": res.trust_level.value,
                "confidence": res.confidence,
                "false_positive": res.risk_level == RiskLevel.HIGH,
            })

        # 2. Evaluate Tampered Samples
        tampered_keys = [
            ("tampered_text_edit", "Text Alteration / Corrupted Checksum ID"),
            ("tampered_date_change", "Chronological Paradox (Expiry Precedes Issue)"),
            ("tampered_metadata", "Manipulated Metadata / Inverted Timestamps"),
            ("tampered_copy_move", "Visual Copy-Move Patch Duplication"),
            ("tampered_post_sign_resave", "Post-Signature Incremental Text Modification"),
            ("tampered_font_swap", "High Font Variability In Short Document"),
        ]

        for key, description in tampered_keys:
            file_path = dataset[key]
            raw_bytes = file_path.read_bytes()
            ext = file_path.suffix.lower()
            mime = "image/png" if ext == ".png" else "application/pdf"

            bundle = ingest_document(raw_bytes, file_path.name, ext, mime, file_path)
            res = verify_bundle(bundle)
            detected = res.risk_level in (RiskLevel.HIGH, RiskLevel.MEDIUM)
            flagged_checks = list({f.source for f in res.findings if f.severity in (Severity.HIGH, Severity.MEDIUM)})

            tampered_results.append({
                "tamper_type": description,
                "sample_key": key,
                "risk_level": res.risk_level.value,
                "detected": detected,
                "flagged_by": ", ".join(flagged_checks) or "None",
            })

        # Calculate metrics
        false_alarms = sum(1 for g in genuine_results if g["false_positive"])
        total_tampered = len(tampered_results)
        detected_tampered = sum(1 for t in tampered_results if t["detected"])
        detection_rate = (detected_tampered / total_tampered) * 100.0 if total_tampered else 0.0

        return {
            "genuine_results": genuine_results,
            "tampered_results": tampered_results,
            "false_alarms_count": false_alarms,
            "total_genuine": len(genuine_results),
            "tampered_total": total_tampered,
            "tampered_detected": detected_tampered,
            "detection_rate_pct": detection_rate,
        }


def format_redteam_table(results: dict[str, Any]) -> str:
    """Format evaluation results into a Markdown table."""
    lines = [
        "## Red-Team Evaluation Summary (C7)",
        "",
        "> **DISCLAIMER:** These synthetic benchmark results are generated programmatically and do not",
        "> represent real-world accuracy across arbitrary in-the-wild documents.",
        "",
        "### 1. Genuine Baseline (False-Positive Evaluation)",
        "| Sample | Risk Level | Trust Level | Confidence | Result |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for g in results["genuine_results"]:
        status_icon = "PASS (Clean)" if not g["false_positive"] else "FAIL (False Positive)"
        lines.append(f"| {g['sample']} | {g['risk']} | {g['trust']} | {g['confidence']:.2f} | {status_icon} |")

    lines.extend([
        "",
        f"**Genuine Samples False-Alarm Rate:** {results['false_alarms_count']} / {results['total_genuine']} HIGH results (Target: 0)",
        "",
        "### 2. Programmatically Tampered Variants Evaluation",
        "| Tamper Variant | Risk Level | Detected? | Flagged By Forensic Check |",
        "| :--- | :--- | :--- | :--- |",
    ] )

    for t in results["tampered_results"]:
        det_icon = "YES" if t["detected"] else "NO"
        lines.append(f"| {t['tamper_type']} | {t['risk_level']} | {det_icon} | {t['flagged_by']} |")

    lines.extend([
        "",
        f"**Tamper Detection Rate:** {results['detection_rate_pct']:.1f}% ({results['tampered_detected']}/{results['tampered_total']} detected)",
    ])

    return "\n".join(lines)


if __name__ == "__main__":
    res = evaluate_dataset()
    print(format_redteam_table(res))
