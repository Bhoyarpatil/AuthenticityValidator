"""
audit/scripts/test_api_fixtures.py

Tests all synthetic fixtures in audit/fixtures/ against the live /v1/verify API endpoint.
Captures full response JSON, timing, HTTP codes, check execution stats, findings,
and measures OCR accuracy for fixtures that include ground-truth text (.truth.txt).

Also tests reference document combinations (R01 same doc resaved, R02 same type other holder, R03 fee receipt).
Saves results to audit/out/api_results.json.
"""

import os
import sys
import json
import time
from pathlib import Path
import httpx
from rapidfuzz.distance import Levenshtein

API_URL = "http://127.0.0.1:8000/v1/verify"
FIXTURES_DIR = Path("audit/fixtures")
OUT_FILE = Path("audit/out/api_results.json")
MANIFEST_FILE = FIXTURES_DIR / "manifest.json"

def get_mime(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return "application/pdf"
    elif lower.endswith(".png"):
        return "image/png"
    elif lower.endswith(".jpg") or lower.endswith(".jpeg"):
        return "image/jpeg"
    elif lower.endswith(".docx"):
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif lower.endswith(".txt"):
        return "text/plain"
    return "application/octet-stream"

def main():
    if not FIXTURES_DIR.exists():
        print(f"Error: {FIXTURES_DIR} does not exist.")
        sys.exit(1)

    with open(MANIFEST_FILE, "r", encoding="utf-8") as f:
        manifest_data = json.load(f)

    items = []
    for fname, meta in manifest_data.items():
        prefix = fname[:3]
        if prefix.startswith("G"):
            cat = "genuine"
        elif prefix.startswith("T"):
            cat = "tampered"
        elif prefix.startswith("X"):
            cat = "invalid_or_adversarial"
        elif prefix.startswith("R"):
            cat = "reference_doc"
        else:
            cat = "other"
            
        expected_risk = "LOW" if meta.get("truth") == "genuine" else ("HIGH" if meta.get("truth") == "tampered" else "UNVERIFIABLE")
        items.append({
            "id": fname.split(".")[0],
            "file": fname,
            "category": cat,
            "truth": meta.get("truth", "unknown"),
            "note": meta.get("note", ""),
            "expected_risk": expected_risk,
            "mime": get_mime(fname)
        })

    results = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "summary": {
            "total_fixtures": len(items),
            "total_runs": 0,
            "success_responses": 0,
            "error_responses": 0,
        },
        "runs": [],
        "reference_tests": [],
        "ocr_evaluations": []
    }

    client = httpx.Client(timeout=45.0)

    # 1. Test each fixture individually
    print(f"--- Running API verification for {len(items)} fixtures ---")
    for item in items:
        file_path = FIXTURES_DIR / item["file"]
        if not file_path.exists():
            print(f"[SKIP] File not found: {file_path}")
            continue

        print(f"Testing {item['id']}: {item['file']} ({item['category']})...", end=" ")
        results["summary"]["total_runs"] += 1

        t0 = time.time()
        try:
            with open(file_path, "rb") as f:
                content = f.read()

            files = {"file": (item["file"], content, item["mime"])}

            resp = client.post(API_URL, files=files)
            elapsed = round((time.time() - t0) * 1000, 2)

            run_entry = {
                "id": item["id"],
                "file": item["file"],
                "category": item["category"],
                "truth": item["truth"],
                "note": item["note"],
                "expected_risk": item["expected_risk"],
                "http_status": resp.status_code,
                "elapsed_ms": elapsed,
            }

            if resp.status_code == 200:
                results["summary"]["success_responses"] += 1
                body = resp.json()
                run_entry["verdict"] = {
                    "document_id": body.get("document_id"),
                    "risk_level": body.get("risk_level"),
                    "confidence": body.get("confidence"),
                    "trust_ladder": body.get("trust_ladder"),
                    "findings_count": len(body.get("findings", [])),
                    "confidence_boosters_count": len(body.get("confidence_boosters", [])),
                    "doc_type": body.get("extracted_data", {}).get("document_type"),
                    "checks_executed": list(body.get("pipeline_details", {}).get("checks_executed", [])),
                    "passport_present": bool(body.get("passport")),
                    "has_sha256": bool(body.get("sha256")),
                }
                run_entry["findings"] = [
                    {
                        "id": f.get("id"),
                        "severity": f.get("severity"),
                        "title": f.get("title"),
                        "source": f.get("source"),
                        "evidence": f.get("evidence"),
                    }
                    for f in body.get("findings", [])
                ]
                run_entry["confidence_boosters"] = body.get("confidence_boosters", [])
                print(f"OK ({resp.status_code}) -> Risk: {body.get('risk_level')}, Trust: {body.get('trust_ladder', {}).get('current_level')}, Findings: {len(body.get('findings', []))}")
            else:
                results["summary"]["error_responses"] += 1
                try:
                    err_json = resp.json()
                except Exception:
                    err_json = resp.text
                run_entry["error"] = err_json
                print(f"HTTP {resp.status_code} ({err_json})")

            results["runs"].append(run_entry)

        except Exception as e:
            elapsed = round((time.time() - t0) * 1000, 2)
            results["summary"]["error_responses"] += 1
            results["runs"].append({
                "id": item["id"],
                "file": item["file"],
                "category": item["category"],
                "truth": item["truth"],
                "note": item["note"],
                "expected_risk": item["expected_risk"],
                "http_status": 0,
                "elapsed_ms": elapsed,
                "exception": str(e),
            })
            print(f"FAILED (Exception: {e})")

        # Check OCR accuracy if ground truth file exists
        truth_file = FIXTURES_DIR / f"{item['file']}.truth.txt"
        if truth_file.exists() and resp.status_code == 200:
            with open(truth_file, "r", encoding="utf-8") as tf:
                truth_text = tf.read().strip()
            
            # Extract OCR text from response
            extracted = body.get("extracted_data", {})
            full_text = extracted.get("raw_text", "")
            
            # Compute distance
            dist = Levenshtein.distance(truth_text, full_text)
            norm_dist = Levenshtein.normalized_distance(truth_text, full_text)
            accuracy = round((1.0 - norm_dist) * 100, 2)

            ocr_entry = {
                "id": item["id"],
                "file": item["file"],
                "truth_length": len(truth_text),
                "ocr_length": len(full_text),
                "edit_distance": dist,
                "character_accuracy_pct": accuracy,
                "truth_sample": truth_text[:100],
                "ocr_sample": full_text[:100],
            }
            results["ocr_evaluations"].append(ocr_entry)
            print(f"   [OCR Eval] {item['file']} -> Accuracy: {accuracy}% (dist: {dist})")

    # 2. Reference comparison tests
    print("\n--- Running Reference Document Comparison Tests ---")
    ref_cases = [
        {
            "test_id": "REF_TEST_01_SAME_CONTENT",
            "doc_file": "G01_certificate.pdf",
            "ref_file": "R01_ref_same_content_resaved.pdf",
            "description": "Same certificate re-saved with identical content/hash",
            "expected_match": True,
            "expected_match_type": "identical_file"
        },
        {
            "test_id": "REF_TEST_02_SAME_TYPE_OTHER_HOLDER",
            "doc_file": "G01_certificate.pdf",
            "ref_file": "R02_ref_same_type_other_holder.pdf",
            "description": "Same certificate type but different candidate name/marks/ID",
            "expected_match": True,
            "expected_match_type": "compared_match"
        },
        {
            "test_id": "REF_TEST_03_DIFFERENT_TYPE_MISMATCH",
            "doc_file": "G02_marksheet.pdf",
            "ref_file": "R03_ref_fee_receipt.pdf",
            "description": "Marksheet uploaded with fee receipt as reference (mismatch)",
            "expected_match": False,
            "expected_match_type": "mismatched_type"
        },
        {
            "test_id": "REF_TEST_04_IMAGE_MARKSHEET_WITH_FEE_RECEIPT",
            "doc_file": "G03_marksheet.png",
            "ref_file": "R03_ref_fee_receipt.pdf",
            "description": "PNG marksheet uploaded with PDF fee receipt reference",
            "expected_match": False,
            "expected_match_type": "mismatched_type"
        }
    ]

    for rc in ref_cases:
        doc_p = FIXTURES_DIR / rc["doc_file"]
        ref_p = FIXTURES_DIR / rc["ref_file"]
        print(f"Testing {rc['test_id']}: {rc['description']}...", end=" ")

        with open(doc_p, "rb") as df, open(ref_p, "rb") as rf:
            doc_bytes = df.read()
            ref_bytes = rf.read()

        doc_mime = get_mime(rc["doc_file"])
        ref_mime = get_mime(rc["ref_file"])

        files = {
            "file": (rc["doc_file"], doc_bytes, doc_mime),
            "reference_file": (rc["ref_file"], ref_bytes, ref_mime)
        }

        t0 = time.time()
        resp = client.post(API_URL, files=files)
        elapsed = round((time.time() - t0) * 1000, 2)

        ref_entry = {
            "test_id": rc["test_id"],
            "description": rc["description"],
            "doc_file": rc["doc_file"],
            "ref_file": rc["ref_file"],
            "http_status": resp.status_code,
            "elapsed_ms": elapsed,
        }

        if resp.status_code == 200:
            body = resp.json()
            ref_bundle = body.get("extracted_data", {}).get("reference_bundle", {})
            findings = [f for f in body.get("findings", []) if "reference" in f.get("source", "").lower() or "reference" in f.get("id", "").lower()]
            
            ref_entry["risk_level"] = body.get("risk_level")
            ref_entry["trust_level"] = body.get("trust_ladder", {}).get("current_level")
            ref_entry["reference_bundle"] = ref_bundle
            ref_entry["reference_findings"] = findings

            print(f"OK ({resp.status_code}) -> Risk: {body.get('risk_level')}, Ref findings: {len(findings)}, Ref bundle match_status: {ref_bundle.get('match_status')}")
        else:
            ref_entry["error"] = resp.text
            print(f"HTTP {resp.status_code}")

        results["reference_tests"].append(ref_entry)

    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    print(f"\n[DONE] API results saved to {OUT_FILE}")

if __name__ == "__main__":
    main()
