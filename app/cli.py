"""Command Line Interface for Authenticity Validator (C10)."""
import argparse
import json
import sys
from pathlib import Path

from app.api.verify import verify_bundle
from app.core.ingest import ingest_document
from app.core.signing import signer
from app.core.template_registry import template_registry
from app.models.schemas import EvidencePassport
from app.report.pdf_report import generate_pdf_report
from redteam.evaluator import evaluate_dataset, format_redteam_table


def cli_verify_file(
    file_path: Path,
    reference_path: Path | None = None,
    output_format: str = "json",
    output_file: Path | None = None,
) -> int:
    """Verify a single document file."""
    if not file_path.exists():
        print(f"Error: File not found: {file_path}", file=sys.stderr)
        return 1

    raw_bytes = file_path.read_bytes()
    ext = file_path.suffix.lower()
    mime = "application/pdf" if ext == ".pdf" else "image/png" if ext == ".png" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    bundle = ingest_document(raw_bytes, file_path.name, ext, mime, file_path)

    ref_bundle = None
    if reference_path and reference_path.exists():
        r_bytes = reference_path.read_bytes()
        r_ext = reference_path.suffix.lower()
        r_mime = "application/pdf" if r_ext == ".pdf" else "image/png"
        ref_bundle = ingest_document(r_bytes, reference_path.name, r_ext, r_mime, reference_path)

    result = verify_bundle(bundle, ref_bundle)

    if output_format.lower() == "pdf":
        pdf_bytes = generate_pdf_report(result)
        out_target = output_file or file_path.with_name(f"{file_path.stem}_verification_report.pdf")
        out_target.write_bytes(pdf_bytes)
        print(f"PDF report successfully saved to: {out_target}")
    else:
        out_json = json.dumps(result.model_dump(mode="json"), indent=2)
        if output_file:
            output_file.write_text(out_json, encoding="utf-8")
            print(f"JSON report saved to: {output_file}")
        else:
            print(out_json)

    # Return exit code based on risk
    return 0 if result.risk_level.value in ("LOW", "UNVERIFIABLE") else 2


def cli_batch_verify(folder_path: Path, output_dir: Path | None = None) -> int:
    """Batch verify all documents in a folder (C10)."""
    if not folder_path.is_dir():
        print(f"Error: Directory not found: {folder_path}", file=sys.stderr)
        return 1

    target_dir = output_dir or (folder_path / "verification_reports")
    target_dir.mkdir(parents=True, exist_ok=True)

    supported_exts = {".pdf", ".png", ".jpg", ".jpeg", ".docx"}
    files = [f for f in folder_path.iterdir() if f.suffix.lower() in supported_exts]

    print(f"Batch verifying {len(files)} documents in {folder_path}...")
    summary = []

    for f in files:
        try:
            raw_bytes = f.read_bytes()
            ext = f.suffix.lower()
            mime = "application/pdf" if ext == ".pdf" else "image/png"
            bundle = ingest_document(raw_bytes, f.name, ext, mime, f)
            res = verify_bundle(bundle)

            out_report = target_dir / f"{f.stem}_report.json"
            out_report.write_text(json.dumps(res.model_dump(mode="json"), indent=2), encoding="utf-8")

            summary.append({"filename": f.name, "risk": res.risk_level.value, "trust": res.trust_level.value, "confidence": res.confidence})
            print(f"  [{res.risk_level.value}] {f.name} (Trust {res.trust_level.value}) -> {out_report.name}")
        except Exception as e:
            print(f"  [ERROR] {f.name}: {e}", file=sys.stderr)

    print(f"\nBatch verification complete. Reports saved to {target_dir}")
    return 0


def cli_verify_report(report_path: Path) -> int:
    """Offline verification of an Evidence Passport report JSON (C4)."""
    if not report_path.exists():
        print(f"Error: Report file not found: {report_path}", file=sys.stderr)
        return 1

    try:
        report_data = json.loads(report_path.read_text(encoding="utf-8"))
        if "passport" not in report_data or not report_data["passport"]:
            print("Error: Report JSON is missing the 'passport' cryptographic attestation object.", file=sys.stderr)
            return 1

        passport = EvidencePassport(**report_data["passport"])
        valid, reason = signer.verify_passport(report_data, passport)

        if valid:
            print(f"VALID REPORT: {reason}")
            print(f"Document SHA-256: {passport.document_sha256}")
            print(f"Report SHA-256:   {passport.report_sha256}")
            print(f"Signed At:        {passport.signed_at}")
            return 0
        else:
            print(f"TAMPER DETECTED: {reason}", file=sys.stderr)
            return 1
    except Exception as e:
        print(f"Failed to verify report: {e}", file=sys.stderr)
        return 1


def cli_run_redteam(output_dir: Path | None = None) -> int:
    """Run red-team synthetic evaluation benchmark (C7)."""
    print("Running Red-Team Synthetic Evaluation Benchmark...")
    results = evaluate_dataset()
    table = format_redteam_table(results)
    print("\n" + table)

    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
        out_file = output_dir / "redteam_benchmark.md"
        out_file.write_text(table, encoding="utf-8")
        print(f"\nBenchmark results saved to: {out_file}")

    return 0


def cli_register_template(template_id: str, name: str, sample_file: Path) -> int:
    """Register a genuine layout template from a sample document (C6)."""
    if not sample_file.exists():
        print(f"Error: Sample file not found: {sample_file}", file=sys.stderr)
        return 1

    raw = sample_file.read_bytes()
    ext = sample_file.suffix.lower()
    mime = "application/pdf" if ext == ".pdf" else "image/png"
    bundle = ingest_document(raw, sample_file.name, ext, mime, sample_file)

    reg_info = template_registry.register_template(
        template_id=template_id,
        name=name,
        category="certificate",
        text_content=bundle.full_text,
        page_count=bundle.page_count,
    )
    print(f"Successfully registered template '{name}' (ID: {template_id}, Anchors: {reg_info['anchors_count']})")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Authenticity Validator Enterprise CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # verify
    verify_p = subparsers.add_parser("verify", help="Verify a document file")
    verify_p.add_argument("file", type=Path, help="Path to document (PDF, PNG, JPG, DOCX)")
    verify_p.add_argument("--reference", type=Path, default=None, help="Optional genuine reference file")
    verify_p.add_argument("--format", choices=["json", "pdf"], default="json", help="Report format")
    verify_p.add_argument("--output", type=Path, default=None, help="Output destination file")

    # batch
    batch_p = subparsers.add_parser("batch", help="Batch verify all documents in a directory")
    batch_p.add_argument("folder", type=Path, help="Directory containing documents")
    batch_p.add_argument("--output-dir", type=Path, default=None, help="Directory to save verification reports")

    # verify-report
    rep_p = subparsers.add_parser("verify-report", help="Verify Evidence Passport report integrity offline")
    rep_p.add_argument("report", type=Path, help="Path to report JSON")

    # red-team
    rt_p = subparsers.add_parser("red-team", help="Run red-team synthetic document benchmark")
    rt_p.add_argument("--output-dir", type=Path, default=None, help="Directory to save benchmark output")

    # register-template
    tpl_p = subparsers.add_parser("register-template", help="Register a genuine layout template")
    tpl_p.add_argument("template_id", help="Unique template identifier")
    tpl_p.add_argument("name", help="Template name")
    tpl_p.add_argument("sample", type=Path, help="Path to genuine sample document")

    args = parser.parse_args()

    if args.command == "verify":
        sys.exit(cli_verify_file(args.file, args.reference, args.format, args.output))
    elif args.command == "batch":
        sys.exit(cli_batch_verify(args.folder, args.output_dir))
    elif args.command == "verify-report":
        sys.exit(cli_verify_report(args.report))
    elif args.command == "red-team":
        sys.exit(cli_run_redteam(args.output_dir))
    elif args.command == "register-template":
        sys.exit(cli_register_template(args.template_id, args.name, args.sample))


if __name__ == "__main__":
    main()
