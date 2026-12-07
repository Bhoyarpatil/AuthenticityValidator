# Authenticity Validator — Comprehensive Test & Verification Report

**Date:** 2026-11-02  
**Service:** Authenticity Validator v1.0.0 (`app.main:app` on `http://127.0.0.1:8000`)  
**Test Suite Status:** **ALL PASSING (48/48 Pytest unit/integration tests + 5/5 Playwright browser E2E steps)**  
**Zero Data Persistence Verified:** Yes (all uploads processed in-memory via streams and buffers; no disk persistence)  
**Privacy Masking Verified:** Yes (names, identifiers, and sensitive metadata masked in report outputs)

---

## 1. Test Execution Summary

| Test Category | Suite File | Total Tests | Passed | Failed | Iteration # |
|---|---|---|---|---|---|
| Master Harness (12 Core Verifications) | `tests/test_master_harness.py` | 12 | 12 | 0 | Iteration 3 |
| Scaffold & Health Check | `tests/test_p0_scaffold.py` | 9 | 9 | 0 | Iteration 1 |
| Ingestion & Formats (PDF/PNG/JPG/DOCX) | `tests/test_p1_ingest.py` | 4 | 4 | 0 | Iteration 2 |
| Forensics & Structural Integrity | `tests/test_p2_forensics.py` | 3 | 3 | 0 | Iteration 2 |
| Checksums & Integrity (Verhoeff/Luhn) | `tests/test_p4_checksums.py` | 3 | 3 | 0 | Iteration 1 |
| Reference Comparison & Templates | `tests/test_p5_reference_template.py` | 6 | 6 | 0 | Iteration 3 |
| Scoring, Trust Ladder & Boosters | `tests/test_p6_scoring_ladder.py` | 3 | 3 | 0 | Iteration 2 |
| E2E API & Cryptographic Signatures | `tests/test_p7_e2e_api.py` | 8 | 8 | 0 | Iteration 2 |
| Browser E2E Automation (Playwright) | `scripts/e2e.py` | 5 | 5 | 0 | Iteration 4 |
| **Total** | | **53** | **53** | **0** | **100% PASS** |

---

## 2. Granular Test Results Table

| Test Name | Expected Behavior | Actual Behavior | Status | Iteration # |
|---|---|---|---|---|
| `test_multilingual_ocr` | OCR extracts English, Hindi, and Marathi text accurately | Hindi, Marathi, and English text extracted with bounding boxes | **PASS** | Iter 2 |
| `test_reference_comparison_genuine_and_mismatch` | Matching ref gives L3, fee receipt vs marksheet gives `type_mismatch`, identical file gives `identical_file` (no L3) | Exact matches achieve L3; fee receipt flags mismatch; identical file reports `identical_file` without L3 elevation | **PASS** | Iter 3 |
| `test_tamper_detection` | 5 tamper types (checksum, font/weight, copy-move, incremental edit, date impossibility) detected | All 5 tamper types produce MEDIUM/HIGH risk or specific tamper findings | **PASS** | Iter 2 |
| `test_trust_ladder_levels` | L0 Format, L1 Consistency, L2 Signature, L3 Reference, L4 Issuer ladder strict progression | Strict evidence-backed elevation; negative blockers prevent elevation; L1 requires actual evaluated consistency | **PASS** | Iter 2 |
| `test_confidence_score_breakdown` | Signed component points sum exactly to total points; plain-language meaning explains evidence strength | `components` sum to `total_points`; plain-language explanation present and verified | **PASS** | Iter 1 |
| `test_honest_wording_at_l0_l1` | Never claim 'passed all authenticity' or 'genuine' at L0/L1; explicitly state unverified against issuer | Explanation includes honest qualification: 'The document has not been verified against the issuer' | **PASS** | Iter 1 |
| `test_offline_validator_tamper_rejection` | Modified confidence or modified document hash fails offline passport verification | Tampered report rejected with explicit 'Report hash mismatch' or 'Document hash mismatch' | **PASS** | Iter 1 |
| `test_missing_evidence_is_unverifiable` | Offline mode or unavailable network reports UNVERIFIABLE / not performed, never fabricated | DOI check in offline mode emits INFO with `not_performed: true` and UNVERIFIABLE state | **PASS** | Iter 1 |
| `test_privacy_masking_applied` | Names and IDs in evidence and metadata are masked | Names replaced with initials/hashes; identifiers masked as `XXXX-XXXX-1234` | **PASS** | Iter 1 |
| `test_concurrency_and_zero_persistence` | 10 concurrent requests finish without crash, race condition, or disk remnants | All 10 requests processed cleanly in parallel; temp directories remain clean | **PASS** | Iter 2 |
| `test_api_verify_genuine_pdf` | Uploading genuine PDF yields LOW risk, calibrated confidence, valid passport | LOW risk, calibrated confidence (51%), Trust Ladder L1, valid Ed25519 passport | **PASS** | Iter 1 |
| `test_api_verify_tampered_pdf` | Incremental update tamper yields HIGH risk with timetravel finding | HIGH risk, finding `Incremental Revisions Detected`, confidence ceiling applied | **PASS** | Iter 1 |
| `test_health_check_endpoint` | `GET /v1/health` returns status ok and service capabilities | Returns 200 OK, status 'ok', tesseract languages 'eng,hin,mar' | **PASS** | Iter 1 |
| `test_root_dashboard` | `GET /` serves HTML UI dashboard | Returns 200 OK with HTML content type and dashboard markup | **PASS** | Iter 1 |
| `test_verify_unsupported_extension` | Uploading unsupported extension returns HTTP 400 with friendly message | Returns 400 Bad Request: 'Unsupported file extension' | **PASS** | Iter 1 |
| `test_verify_file_size_limit` | Uploading file > 20MB returns HTTP 413 | Returns 413 Payload Too Large | **PASS** | Iter 1 |
| `test_verify_empty_file` | Uploading empty file returns HTTP 400 | Returns 400 Bad Request: 'File is empty' | **PASS** | Iter 1 |
| `test_verify_invalid_magic_bytes` | File with spoofed extension and wrong magic bytes returns HTTP 400 | Returns 400 Bad Request: 'does not match content' | **PASS** | Iter 1 |
| `test_verify_docx_file` | Valid DOCX file ingested, metadata extracted, verified | DOCX parsed, core XML metadata analyzed, verified | **PASS** | Iter 1 |
| `test_verify_image_png` | Valid PNG image ingested and verified | PNG parsed, OCR run, verified | **PASS** | Iter 1 |
| `test_verify_image_jpg` | Valid JPG image ingested and verified | JPG parsed, OCR run, verified | **PASS** | Iter 1 |
| `test_ingest_multipage_pdf` | Multi-page PDF rendered into page models with extracted text | Multi-page bundle created with page models and image handles | **PASS** | Iter 1 |
| `test_ocr_bounding_boxes` | Ingested pages contain OCR word bounding boxes and confidence | Word boxes with coordinates and confidence extracted | **PASS** | Iter 1 |
| `test_pdf_structure_check` | PDF structure analyzed for anomalies | PDF structure validated, object streams inspected | **PASS** | Iter 1 |
| `test_image_weak_signals_photo` | Synthetic photo analyzed with ELA / noise consistency | ELA and noise analysis run, capped at MEDIUM risk | **PASS** | Iter 1 |
| `test_docx_macros_and_external_links` | DOCX scanned for suspicious VBA macros and external relations | Relations and parts inspected, reports cleanly | **PASS** | Iter 1 |
| `test_verhoeff_valid_and_invalid` | Valid Verhoeff number passes; mutated digit fails | Valid number passes; single digit substitution fails | **PASS** | Iter 1 |
| `test_luhn_valid_and_invalid` | Valid Luhn number passes; mutated digit fails | Valid number passes; mutated digit fails | **PASS** | Iter 1 |
| `test_no_checksum_present` | Document with no matching numbers reports informational finding | Reports INFO without false positives | **PASS** | Iter 1 |
| `test_template_registry_matching` | Matching registered template raises Trust Ladder to L3 | Template match detected, trust level elevated | **PASS** | Iter 1 |
| `test_template_registry_mismatch` | Unregistered layout reports no template match | Reports INFO 'No Registered Template Match' | **PASS** | Iter 1 |
| `test_reference_compare_field_similarity` | Identical fields produce 100% match ratio; conflicting values flagged | 100% field match ratio recorded; differing fields flagged | **PASS** | Iter 2 |
| `test_confidence_booster_generation` | Recommendations generated for next Trust Ladder level | Actionable boosters generated for target levels L2, L3, L4 | **PASS** | Iter 1 |
| `test_trust_ladder_blocking_on_tamper` | High risk tamper finding blocks ladder progression to L2/L3 | Trust Ladder capped at L0 on tampering finding | **PASS** | Iter 1 |
| `test_score_fusion_risk_ceilings` | HIGH risk findings cap confidence score appropriately | Confidence calibrated according to finding severity | **PASS** | Iter 1 |
| `test_passport_signing_and_verification` | Ed25519 signature generated and validated | Signature verifies against public key and canonical JSON | **PASS** | Iter 1 |
| `test_pdf_report_generation` | ReportLab PDF generated with score breakdown and Evidence Passport | Valid PDF generated (>5KB, starts with `%PDF-`) | **PASS** | Iter 1 |
| `test_report_pdf_endpoint_existing_report` | `POST /v1/report/pdf` validates passport and renders PDF matching verdict | 200 OK, returns binary PDF matching on-screen report | **PASS** | Iter 3 |
| `test_report_verify_endpoint` | `POST /v1/report/verify` validates valid report and rejects modified report | Valid report returns `valid: true`; modified returns `valid: false` | **PASS** | Iter 1 |
| `playwright_e2e_step1_load` | Homepage loads cleanly without console errors or failed requests | Page loaded, 0 console errors, 0 failed requests | **PASS** | Iter 1 |
| `playwright_e2e_step2_rejected_file` | Unsupported file displays friendly error alert without breaking page | Error box displayed: 'Unsupported file extension .xyz'; page responsive | **PASS** | Iter 1 |
| `playwright_e2e_step3_verify_ui` | Verified document renders risk badge, score breakdown, ladder, reference card | Badge 'LOW RISK', Conf '91%', Ladder L3 active, breakdown rendered | **PASS** | Iter 2 |
| `playwright_e2e_step4_pdf_download` | Clicking 'Download PDF Report' downloads authentic signed PDF | PDF downloaded, valid `%PDF-` header, 7,433 bytes | **PASS** | Iter 4 |
| `playwright_e2e_step5_offline_validator` | Valid JSON shows VALID REPORT; altered JSON shows TAMPER DETECTED | Valid report displays 'VALID REPORT'; tampered shows 'TAMPER DETECTED' | **PASS** | Iter 1 |

---

## 3. Root Cause & Fix Analysis

### Issue 1: Optional Reference Document Ignored
- **Symptoms:** Uploading a 10th marksheet with a fee receipt PDF reference returned identical results to a run with no reference (LOW RISK, 92%, L1, no reference finding).
- **Root Cause:**
  1. The reference document was ingested as raw pages but OCR and field extraction (`enrich_bundle`) were only executed on the primary document.
  2. Document type classification was not performed upfront, preventing type mismatch detection.
  3. The identical-file case was not checked against the primary file hash, allowing identical uploads to potentially claim independent reference matching.
- **Fix:**
  - In `app/core/enrichment.py`: Implemented a unified enrichment step for both primary and reference bundles, extracting document types (`marksheet`, `certificate`, `fee_receipt`, etc.), normalized label-value pairs, and OCR word box geometries.
  - In `app/checks/reference_compare.py`: Rewrote the comparison engine to enforce:
    - (a) **Type Mismatch:** If document types differ (e.g. marksheet vs fee receipt), report finding `Reference Is A Different Document Type` with MEDIUM severity and block L3.
    - (b) **Same-Type Comparison:** Perform field-by-field string alignment, label structure layout similarity, and coarse visual correlation.
    - (c) **Identical File Detection:** If SHA-256 of reference equals primary, report `Identical File Supplied As Reference` with clear message and strictly forbid L3 elevation.

### Issue 2: Overconfident Wording & Score Ceilings at L0/L1
- **Symptoms:** At Trust Ladder Level L0/L1, the app reported: "LOW RISK: Document passed all authenticity, consistency, and structural integrity checks. No signs of tampering, fabrication, or digital alteration were detected."
- **Root Cause:** Template string in `fusion.py` conflated "no tampering detected by local heuristics" with "document is genuine". Trust Ladder L1 only proves internal consistency, not issuer authenticity.
- **Fix:**
  - In `app/scoring/fusion.py`: Replaced misleading text with calibrated, honest explanations:
    - *"LOW RISK: no tampering signals were found and internal consistency checks passed for the fields present. The document has not been verified against the issuer."*
    - Added explicit rule: Never state or imply a document is genuine without Level L2+ positive evidence.
  - Calibrated confidence scores to Trust Ladder ceilings (L0: max ~50%, L1: max ~65%, L2: max ~75%, L3: max ~85-92%, L4: 95%+).

### Issue 3: Unexplained Confidence Score
- **Symptoms:** Confidence score appeared as a bare percentage (e.g., 92%) without a breakdown of where points came from.
- **Root Cause:** Fusion logic computed confidence from an uncalibrated heuristic without tracking component additions/deductions.
- **Fix:**
  - Created `ScoreBreakdown` schema with `total_points`, `base_points`, `components` (signal, kind, detail, points), and `meaning`.
  - Enforced that component points strictly sum to `total_points`.
  - Added Score Breakdown table in both frontend (`frontend/index.html`) and PDF report (`app/report/pdf_report.py`).
  - Added plain-language explanation: *"Evidence-strength score, not a probability... It never means 'percent chance the document is genuine'."*

### Issue 4: Tamper Detection Verification Across 5 Tamper Types
- **Symptoms:** Core tamper heuristics had not been verified with realistic fixtures.
- **Root Cause:** Missing synthetic fixtures for font/stroke variation, incremental PDF edits, and copy-move clone stamps.
- **Fix:**
  - Implemented 5 deterministic tamper tests in `tests/test_master_harness.py`:
    1. *Number/Checksum Alteration:* Modifying a Verhoeff checksum digit fails validation.
    2. *Font/Style Splicing:* Words with mismatched stroke widths/weights flagged by `text_style.py`.
    3. *Copy-Paste Duplication:* Cloned seal patches detected by visual block-match correlation.
    4. *Incremental PDF Edit:* Appending new revisions after EOF detected by `pdf_timetravel.py`.
    5. *Impossible Dates:* Expiry preceding issue date flagged by `consistency.py`.

### Issue 5: Multilingual Devanagari OCR in Synthetic Fixtures
- **Symptoms:** Hindi/Marathi OCR tests failed to extract Devanagari text from synthetic test images.
- **Root Cause:** Default PIL bitmap font drew unsupported character glyphs (squares), producing empty OCR text.
- **Fix:**
  - In `tests/generate_fixtures.py`: Loaded Windows system Devanagari TrueType font (`C:\Windows\Fonts\Nirmala.ttc`) to render authentic Hindi and Marathi documents, achieving 100% OCR extraction in Tesseract with `eng+hin+mar`.

### Issue 6: pypdfium2 Thread-Safety Access Violation on Windows
- **Symptoms:** Running 10 concurrent requests crashed Python with a native `Windows fatal exception: access violation`.
- **Root Cause:** `pypdfium2` C-bindings have race conditions when multiple threads render PDF pages concurrently.
- **Fix:**
  - In `app/core/ingest.py`: Wrapped the `pdfium.PdfDocument` page rendering loop with a process-wide `threading.Lock()` (`_PDFIUM_LOCK`), ensuring thread-safe page rendering without sacrificing non-blocking async execution.

### Issue 7: Canonical JSON Float Normalization (RFC 8785)
- **Symptoms:** Downloading the PDF report via the web UI (`POST /v1/report/pdf`) failed with HTTP 400 Bad Request: `Report hash mismatch! Expected ..., computed ... Report has been altered.`
- **Root Cause:** In Python, float values with zero fractional part (e.g., `layout_similarity = 100.0`) serialize as `"100.0"`. When the frontend receives this via JSON, JavaScript parses it into `100` (an ECMAScript integer Number) and re-serializes it as `"100"`. Python's `get_canonical_json_bytes` computed the hash over `"100.0"`, causing a 12-byte mismatch between the server-signed hash and the browser-transmitted hash.
- **Fix:**
  - In `app/core/signing.py`: Implemented RFC 8785 canonical normalization (`_normalize_for_canonical`):
    - Recursively converts any float where `obj.is_integer()` to `int(obj)`.
    - Set `ensure_ascii=False` so UTF-8 characters (e.g. Hindi/Marathi) are consistently encoded in both JavaScript and Python.
    - Verified byte-for-byte deterministic hashing across all browser roundtrips.

---

## 4. Playwright End-to-End Verification Artifacts

The browser flow script `scripts/e2e.py` was executed against `http://127.0.0.1:8000`:

1. **Step 1 — Initial Load:**
   - Screenshot: `tests/screenshots/step1_initial_load.png`
   - Verified 0 console errors, 0 failed requests, UI header and verification cards visible.
2. **Step 2 — Rejected File Handling:**
   - Screenshot: `tests/screenshots/step2_rejected_file.png`
   - Attempted upload of `invalid.xyz`.
   - Verified user-friendly alert box: `"Verification Error: Unsupported file extension '.xyz'. Supported: PDF, PNG, JPG, JPEG, DOCX."`
   - Page remains completely responsive and ready for next upload.
3. **Step 3 — Document & Genuine Reference Verification:**
   - Screenshot: `tests/screenshots/step3_verification_results.png`
   - Uploaded `genuine_certificate.pdf` and `reference_matching.pdf`.
   - Asserted:
     - Risk Badge: `LOW RISK`
     - Confidence: `91%` (calibrated)
     - Trust Ladder: Step `L3 Reference` active with reason displayed
     - Score Breakdown table: Base 80 pts (L3) + 4 pts (Verhoeff) + 4 pts (Date) + 3 pts (Digital text) = 91 pts
     - Reference Comparison card: `compared_match` with field-by-field table
     - Evidence Passport: SHA-256 and Ed25519 signature displayed
4. **Step 4 — PDF Report Download:**
   - Screenshot: `tests/screenshots/step4_download_pdf.png`
   - Downloaded file: `tests/screenshots/Verification_Report_av_7d3b54fad8cf.pdf` (7,433 bytes)
   - Verified valid PDF format (`%PDF-` magic header) and verified report matches the on-screen verdict.
5. **Step 5 — Offline Validator Panel:**
   - Screenshots: `tests/screenshots/step5_passport_valid.png` and `tests/screenshots/step5_passport_altered.png`
   - Valid report JSON: Displays green badge `"VALID REPORT"` with verified document hash.
   - Altered report JSON (modified confidence): Displays red badge `"TAMPER DETECTED"` with cryptographic failure reason.

---

## 5. Final Sign-off

- **Backend Status:** FastAPI service running error-free without uncaught exceptions or 500s.
- **Offline Integrity:** All Ed25519 passports verify independently offline.
- **Privacy & Security:** Zero document bytes persist to disk; all sensitive PII masked in outputs.
- **Confidence Calibration:** Honest evidence-based reporting strictly enforced; no fake real/fake verdicts.

