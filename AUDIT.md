# AUDIT.md – Authenticity Validator (Phase 0)

Method: full read of `app/`, `frontend/index.html`, config files. Status words: WORKING / PARTIAL / STUBBED / BROKEN.
Line numbers refer to the code **as it was before this run's fixes**. Section 4 lists what was changed.

## 1. Root cause of the four reported problems

| # | Symptom | Root cause (file:line) |
|---|---------|------------------------|
| 1 | Reference ignored | `api/verify.py:112` ingests the reference but **never OCRs it or extracts its fields** (`ref_bundle.metadata["extracted_fields"]` is only ever written for the *main* doc, `checks/ocr_fields.py:102`). `reference_compare.py:75` only emits a finding if similarity ≥ 85 %; for any other case (different doc type, low similarity, empty fields) **no finding is emitted at all** → silent ignore. No doc-type comparison, no identical-file (SHA-256) detection, no layout comparison. A reference image (JPEG) has empty `full_text` because OCR never ran on it. |
| 2 | Overconfident wording | `scoring/fusion.py:96-100` – hard-coded sentence "passed all authenticity… No signs of tampering…" for **every** LOW result, regardless of trust level. |
| 3 | Meaningless 92 % | `scoring/fusion.py:90-94` – constants (0.90 / 0.92 / 0.98 / 0.75 / 0.95). Not derived from any signal; no breakdown exists in `models/schemas.py`. |
| 4 | Tamper untested | No test edits an image/text. Worse, for images the consistency/checksum checks run **before** OCR (see 2.1), so for a scanned marksheet they analyse an empty string and still report "Internal Consistency Satisfied". |

## 2. Cross-cutting defects found

1. **Check order bug** – `checks/registry.py:23` uses `pkgutil.iter_modules` (alphabetical). `checksums`, `consistency`, `academic_doi`, `doc_dna` execute before `ocr_fields`, so for images they see no text. OCR-dependent logic is effectively dead for scanned documents.
2. **OCR is optional-dependency fragile** – `ocr_fields.py:67` imports `pytesseract` (not in `requirements.txt`, and it writes the page image to a temp file on disk – conflicts with "nothing written to disk"). OCR exceptions are swallowed (`:73-74`). When Tesseract is missing the function returns at `:63` **before field extraction**, so digital PDFs get no field extraction either.
3. **OCR runs on digital PDF pages too** (`:69`), duplicating text (`models/page.py:26` only de-dups on exact substring).
4. **LOW without analysis** – see section 3.
5. **QR grants L2 with no verification** – `checks/qr.py:64,76` sets `has_verifiable_qr=True` for *any* decodable QR (even `"hello"`); `trust_ladder.py:43` promotes to L2. A forger can add a QR. Over-claim.
6. **Valid-signature = intact only** – `checks/pdf_signature.py:61-95` grants L2 when `status.intact`, without checking signer trust (`status.trusted`). A self-signed forged signature would reach L2.
7. **Hard-coded risk constants** – HIGH always `0.95`, `TrustLevel.L0` (`fusion.py:62-69`) irrespective of evidence.
8. **Frontend XSS** – `frontend/index.html:514-519,506,533` inject `f.title/f.evidence` (which contains OCR text from the uploaded document) via `innerHTML` unescaped.
9. **PDF download re-runs verification** (`index.html:553-574`) instead of rendering what is on screen → verdict/ID can differ; PDF caps findings at 15 (`pdf_report.py:153`) and omits "why not higher".
10. **`alert()`** used for errors (`index.html:470,477`), non-JSON error bodies would throw.
11. **Passport trusts the embedded public key** (`core/signing.py:136`). Offline validator proves self-consistency, not that *this service* issued it; and `passport.document_sha256` is not cross-checked with `report.document_metadata.sha256`.
12. **DNA registry false match** – `core/doc_dna.py:106` – two docs with empty text have identical skeleton hashes → "near-duplicate".
13. **Future-date rule** – `consistency.py:102` only flags year > now+1; a certificate dated next month passes. `dated` / `date of issue` not recognised as issue-role keywords (`:38`).
14. **Template/registry endpoints unauthenticated** (`api/templates.py`) – documented TODO hook only (R7 allowed), listed as limitation.

## 3. Places where LOW RISK can be returned without analysing anything

| Location | Condition |
|----------|-----------|
| `fusion.py:89-109` | No HIGH/MEDIUM finding → LOW, even if text was empty / OCR failed / every check errored. |
| `verify.py:44-53` | A crashing check becomes an INFO finding that is ignored by scoring. |
| `ocr_fields.py:73-74` | OCR exception → empty text → no findings → LOW L1. |
| `trust_ladder.py:59` | L1 is the default whenever no consistency *failure* exists (absence of evidence → L1). |
| `consistency.py:113-121` | Emits "Internal Consistency Satisfied" when zero dates/fields were examined. |
| `fusion.py:38` | UNVERIFIABLE only if Tesseract is **missing**; Tesseract present-but-useless text is not covered. |
| `reference_compare.py:75` | Reference supplied, no finding, LOW. |
| `qr.py:76` | Any QR → L2. |

## 4. Feature status (before fixes)

| Dashboard feature | Status | Evidence |
|-------------------|--------|----------|
| OCR (eng/hin/mar) | **PARTIAL** | Works only if `pytesseract` importable (`ocr_fields.py:67`), runs after other checks (2.1), swallowed errors, whole-page `eng+hin+mar` at default PSM, disk temp files via pytesseract. |
| Field extraction | **PARTIAL** | Keyword-line regex (`:89-100`); skipped entirely when Tesseract missing (`:48-63`); not run for reference. |
| Internal consistency | **PARTIAL** | Real date logic (`consistency.py:60-111`) but ordering bug, no DOB>expiry, weak future rule, reports "satisfied" with no data. |
| Checksums (Verhoeff/Luhn/GSTIN) | **WORKING** | `checksums.py:39-171` (unit-tested). Depends on text being available (OCR order bug). |
| Metadata forensics | **WORKING** (weak signal) | `file_meta.py:59-166`; producer blacklist, date paradox, EXIF software. |
| PDF structure / time-travel | **WORKING** | `pdf_structure.py`, `pdf_timetravel.py` – real parsing & revision diff. |
| Digital signature | **PARTIAL** | pyHanko used, but intact ≠ trusted (2.6). |
| Visual forensics (ELA, copy-move) | **PARTIAL** | `image_weak_signals.py` – ELA std on a re-saved image (meaningless for PNG/screenshots), copy-move = exact 32-px block hash on 256² downscale (only byte-exact clones in perfectly clean images). Capped MEDIUM by design. To be measured, not assumed. |
| QR | **PARTIAL** | Decode only; no verification; wrongly grants L2 (2.5). |
| Template registry | **PARTIAL** | Anchor matching works on text; images need OCR; no UI to register (API only). |
| DOI / Crossref | **PARTIAL** | Real client (`academic_doi.py:17-49`), disabled offline → INFO "unverifiable" (correct). Network path cannot be tested offline. |
| Document DNA | **PARTIAL** | Real SQLite phash registry, disabled by default; empty-text collision (2.12). |
| Reference comparison | **BROKEN** | Section 1 / #1. |
| Issuer (L4) | **STUBBED** | `context["issuer_confirmed"]` is initialised False (`verify.py:33`) and **no code ever sets it**. L4 is unreachable. Must be shown as "not performed". |
| Evidence Passport | **WORKING** | Ed25519 sign/verify (`signing.py`), caveat 2.11. |
| Offline validator | **WORKING** | `/v1/report/verify` + panel. |
| PDF report | **PARTIAL** | Works, but re-verifies, truncates, lacks breakdown (2.9). |
| Upload security | **WORKING** | extension + magic + size stream + docx structure (`upload_validation.py`). Corrupt PDF → 400 via ingest. To be proven by tests. |
| Zero persistence | **PARTIAL** | Temp dir purged (`temp_storage.py`), but the uploaded file is written to disk needlessly (`verify.py:95,111`); pytesseract writes temp images. |

