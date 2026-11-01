# PROGRESS.md - Authenticity Validator Phase Checklist

## Status Legend
- [x] Completed

---

## Phases

- [x] **P0: Scaffold & Foundation**
  - Project configuration (`pyproject.toml`, `requirements.txt`, `.env.example`, `.gitignore`)
  - Permissive licenses verification (`LICENSES.md`)
  - Core security: upload validation (extension + magic bytes), streaming size limit, page limit, decompression-bomb protection, CORS, security headers, auth hook TODO
  - Core utilities: temp storage manager (always deletes per-request dirs), privacy masking, structured logging, signing primitives
  - FastAPI server setup & `/v1/health` endpoint
  - Tests: P0 unit & integration tests passing; ruff passing

- [x] **P1: Document Ingestion Engine**
  - Unified `Page` and `DocumentBundle` models
  - PDF ingestion via `pypdfium2` (multi-page, text extraction, page rendering to image) with `pypdf` fallback
  - Image ingestion (PNG, JPEG) with PIL safe decompression limits
  - DOCX ingestion via `python-docx`
  - Tests: Ingestion tests for all supported types; ruff passing

- [x] **P2: File & PDF Forensics**
  - Metadata analysis: producer/creator, creation/mod dates discrepancy, suspicious tool signatures
  - Font anomaly analysis
  - PDF Time-Travel (C3): incremental update/revision parser, change reconstruction
  - PDF digital signature validation via `pyHanko`
  - DOCX revision & metadata forensic checks
  - Tests: P2 forensic unit tests; ruff passing

- [x] **P3: OCR, Multilingual Extraction & Barcode/QR**
  - Multilingual OCR runner (English, Hindi, Marathi) when Tesseract data is available (C8)
  - Graceful degradation if Tesseract is missing (UNVERIFIABLE with instructions)
  - QR and Barcode decoding via OpenCV (P3, C1)
  - Verification URL handler (safe offline default, no network by default)
  - Tests: P3 extraction tests; ruff passing

- [x] **P4: Consistency, Checksums & Academic Verification**
  - Consistency checks: chronological date logic, numeric formats
  - Checksums: Verhoeff checksum (algorithm from specification), Luhn, GSTIN
  - Academic citation & DOI verification against Crossref (public API, mockable, offline fallback)
  - Tests: Verhoeff tests, checksum tests, Crossref offline/mock tests; ruff passing

- [x] **P5: Reference Comparison, Template Registry & Document DNA**
  - Reference comparison: field-by-field and layout comparison against genuine reference (R4, C1)
  - Template Registry (C6): stores layout/field signatures (never the file), matches future uploads
  - Document DNA (C5): perceptual hash + text-structure fingerprint in SQLite (deletable, off by default)
  - Tests: P5 comparison, template matching, and DNA tests; ruff passing

- [x] **P6: Scoring Fusion, Trust Ladder & Confidence Boosters**
  - Categorical fusion engine: weights in config, hard rule triggers (invalid signature, failed checksum -> HIGH)
  - Trust Ladder (C1): L0 Format Sanity -> L1 Consistency -> L2 Cryptographic -> L3 Reference -> L4 Issuer Confirmed
  - Confidence Boosters (C2): actionable suggestions to elevate trust level
  - Plain language explanation generator (rule-based, with optional LLM hook)
  - Tests: P6 scoring, ladder, and booster tests; ruff passing

- [x] **P7: Evidence Passport & Reports**
  - JSON report generator with privacy masking (R6)
  - PDF report generator via ReportLab with masking
  - Evidence Passport (C4): SHA-256 doc hash, report hash, Ed25519 signature
  - Offline report verification endpoint `/v1/report/verify` and CLI
  - Tests: P7 report generation, masking validation, passport verification tests; ruff passing

- [x] **P8: Calibrated Weak Image Signals**
  - Copy-move detection, ELA, noise/compression analysis
  - Strict calibration: capped at MEDIUM severity, zero false alarms on clean genuine digital/scanned docs
  - Tests: Genuine docs produce 0 HIGHs; ruff passing

- [x] **P9: Red-Team Generator & Evaluation**
  - Red-Team Generator (C7): synthetic genuine documents & 6 tamper variants (text, date, font, copy-move, re-save post-sign, metadata)
  - Evaluation runner measuring detection rates and false-alarm rates (100% detection, 0 false alarms)
  - README disclaimer on synthetic vs real-world accuracy
  - Tests: Red-team test run & evaluation summary; ruff passing

- [x] **P10: Frontend, CLI & Batch Operations**
  - Dark-mode dashboard frontend (single static page, modern, responsive, findings inspection, trust ladder, booster list, report download)
  - CLI (C10): verify file, verify folder/batch, verify report, run red-team, register template
  - Batch verification mode
  - End-to-end API tests (33 tests total)
  - Tests: Full CLI & API integration tests; ruff passing

- [x] **P11: Hardening, Verification & Documentation**
  - Full run of `python scripts/verify_all.py` (ruff, pytest, e2e API, report signing/verify, red-team evaluation -> exit 0)
  - Secret scanning (no keys/secrets in repo)
  - `LICENSES.md` comprehensive review (all permissive, 0 GPL/AGPL)
  - Complete `README.md` and `.env.example`
