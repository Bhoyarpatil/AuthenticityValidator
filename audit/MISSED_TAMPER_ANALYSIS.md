# Missed Tampering Analysis & Forensics Classification

**Document Status:** Complete (Task 1a Pre-Implementation Deliverable)  
**Evaluated Target:** 42 Synthetic Test Documents vs Live API (`http://127.0.0.1:8000/v1/verify`)  
**Scope:** In-depth forensic root-cause analysis for every tampered fixture that was incorrectly evaluated as `LOW` risk.

---

## 1. Summary of Tampered Fixtures Evaluated as `LOW` Risk

During the independent technical audit, 16 tampered documents were submitted to the live verification pipeline. 8 of these 16 were assigned a `LOW` risk rating (50% false negative rate for tampering).

The 8 missed tampered fixtures are:
1. `T02_consistent_forged_marksheet.pdf`
2. `T03_pixel_edit_mark_inconsistent_total.png`
3. `T05_pasted_seal_region.png`
4. `T06a_text_layer_rewritten.pdf`
5. `T08a_percentage_edit_laundered.jpg`
6. `T08b_consistent_edit_laundered.jpg`
7. `T12_fake_doi.pdf`
8. `T13_doi_title_mismatch.pdf`

---

## 2. In-Depth Root Cause Breakdown Per Fixture

### 1. `T02_consistent_forged_marksheet.pdf`
* **What was done:** A student marksheet was generated from scratch with completely fabricated marks (96, 97, 95, 94, 98), total (480/500), and percentage (96.00%). All arithmetic and date logic is internally coherent.
* **Which check should have caught it:** Template Registry Matching (`TemplateMatchCheck`) or Reference Comparison (`ReferenceCompareCheck`) or Issuer Verification (`IssuerVerificationCheck`). In a standalone upload without a reference or registered template, pixel/text forensics cannot prove mathematical fabrication.
* **Why it was missed:** The document is a digitally created PDF with no incremental updates (`Single revision`), no suspicious creator metadata, no contradictory arithmetic, and a well-formed Verhoeff check digit. Because consistency checks passed, it qualified for `L1` trust and `LOW` risk.
* **Classification:** **NOT DETECTABLE BY FORENSICS ALONE (Needs L3/L4 or Limited Analysis)**
  * *Rationale:* A completely synthesized digital document with coherent metadata and arithmetic cannot be flagged as forged by standalone heuristic forensics without a genuine template or issuer record.
  * *Remediation:* Elevating this requires a registered genuine template in the registry or marking documents without cryptographic signatures or templates as **LOW RISK (LIMITED ANALYSIS)** / **INCONCLUSIVE** when evidence is solely self-consistent text.

---

### 2. `T03_pixel_edit_mark_inconsistent_total.png`
* **What was done:** A pixel-level edit replaced Mathematics mark `85` with `95` in the exact same font/style. The stated total remained `382` (which is now mathematically inconsistent with the sum $78 + 95 + 72 + 66 + 81 = 392$).
* **Which check should have caught it:** `InternalConsistencyCheck._check_marks_arithmetic`.
* **Why it was missed:** 
  1. OCR reading of the table text yielded `Total 500` instead of `Total 382 500`. The stated total `382` was swallowed or missed because of the horizontal spacing between the word "Total" and numbers.
  2. Because the total row regex `_SUBJECT_ROW` expects `Total <obtained> <max>` on one line, when OCR reads `Total 500`, `total_row` had `obtained=500` and no max, or failed matching, aborting the arithmetic cross-check.
* **Classification:** **FIXABLE**
  * *Fix:* Enhance `_check_marks_arithmetic` to parse marks tables more robustly (e.g. matching `Total\s+(\d+)\s+(\d+)` or scanning numbers following Total) and cross-checking the percentage. If `percentage: 76.40%` exists and subjects add to `392/500 = 78.4%`, that percentage mismatch triggers a `MEDIUM`/`HIGH` finding.

---

### 3. `T05_pasted_seal_region.png`
* **What was done:** The circular official university seal at $(980, y)$ was cropped and pasted to another location $(140, y)$ on the document (copy-move forgery).
* **Which check should have caught it:** `WeakImageSignalsCheck._detect_cloned_patches`.
* **Why it was missed:** The detector downscaled the image from $1240 \times 1754$ down to $256 \times 256$, and used a block size of 32 with a step of 16. Downscaling severely distorted high-frequency seal details, preventing block byte-hashes from matching.
* **Classification:** **FIXABLE**
  * *Fix:* Implement multi-scale or perceptual hash / feature-based patch matching (or moderate resolution block matching at $512 \times 512$ with robust feature histograms or average hashes) that detects identical non-background visual patches without downscale degradation.

---

### 4. `T06a_text_layer_rewritten.pdf`
* **What was done:** In an original university certificate PDF, the text stream in the content dictionary was edited to replace `"First Class with Distinction"` with `"Distinction with Gold Medal.."`. The PDF was then fully linearized/re-saved with pikepdf without creating an incremental revision trail.
* **Which check should have caught it:** `FileMetadataCheck` (PDF Trailer ID check) / `TextStyleConsistencyCheck` / Document Visual Text Mismatch.
* **Why it was missed:** 
  1. `PdfTimeTravelCheck` only checks for multi-revision `%%EOF` / incremental updates. Re-saving creates a single revision.
  2. In the PDF trailer, the `/ID` array contains two hashes: the first is the document's original creation ID, and the second is the modification ID. When an existing PDF is edited and re-saved, the two IDs diverge (`id[0] != id[1]`), while the creation date and metadata often show discrepancies with internal stream objects. The app did not check for trailer `/ID` divergence.
  3. Furthermore, the document is an unsigned PDF. Without digital signatures, content stream edits cannot be strictly proven without a reference.
* **Classification:** **PARTIALLY FIXABLE (Trailer / Modification Forensics) & LIMITED ANALYSIS**
  * *Fix:* Detect trailer `/ID` array divergence (`ID[0] != ID[1]`) and flag it as a modification indicator (`MEDIUM` severity). For unsigned digital documents with unanchored text layers, mark as **LIMITED ANALYSIS** because digital PDFs without digital signatures can be rewritten arbitrarily.

---

### 5. `T08a_percentage_edit_laundered.jpg`
* **What was done:** The percentage on a marksheet was modified (`76.40` -> `86.40`), and the image was then resized and re-compressed as a JPEG twice ("JPEG laundering" to wipe ELA and compression artifacts). The stated percentage `86.40%` contradicts the subject marks ($382/500 = 76.40\%$).
* **Which check should have caught it:** `InternalConsistencyCheck._check_marks_arithmetic` (semantic level) AND `WeakImageSignalsCheck` / Image Quality Assessment.
* **Why it was missed:** 
  1. Due to overlapping text or OCR artifact, OCR extracted `Percentage: 76.4086.40`, which failed regex `\d{1,3}(?:\.\d+)?` or extracted an invalid float.
  2. ELA score was $7.84$, well below the conservative $45.0$ threshold (JPEG recompression flattens ELA variance).
  3. The file had no EXIF metadata and was compressed, but the system still declared it `LOW` risk.
* **Classification:** **FIXABLE (via Arithmetic Extraction & Limited Analysis for Laundered Images)**
  * *Fix:* Robust percentage extraction handling duplicated digits; and when an image has no EXIF, exhibits low resolution/high compression, and has no verifiable digital origin, it must trigger **LIMITED ANALYSIS / INCONCLUSIVE**.

---

### 6. `T08b_consistent_edit_laundered.jpg`
* **What was done:** All subject marks were edited consistently to $96, 97, 95, 94, 98$ ($480/500 = 96.00\%$), so arithmetic is 100% consistent. The image was then laundered through resize and double JPEG compression.
* **Which check should have caught it:** Visual Forensics / Metadata Forensics.
* **Why it was missed:** Arithmetic is mathematically valid. Re-compression destroys pixel-level splicing traces. EXIF metadata is absent.
* **Classification:** **NOT DETECTABLE BY FORENSICS (Requires Limited Analysis / Inconclusive Classification)**
  * *Rationale:* When all text is consistent, no reference is provided, and the file is an EXIF-less recompressed JPEG raster, physical forensics cannot prove tampering.
  * *Remediation:* The system must recognize this condition and report **INCONCLUSIVE / LOW RISK (LIMITED ANALYSIS)**: *"No tampering signals detected, but forensic analysis was limited because this is a recompressed raster image without EXIF or cryptographic provenance."* Never return plain "LOW RISK".

---

### 7. `T12_fake_doi.pdf`
* **What was done:** A research paper contains a completely fabricated academic DOI: `10.1038/zzfake99128`.
* **Which check should have caught it:** `AcademicDoiCheck`.
* **Why it was missed:** Network checks were disabled (`ENABLE_NETWORK_CHECKS=false`). In offline mode, the check emitted `doi_offline` as an `INFO` finding and left risk at `LOW`.
* **Classification:** **FIXABLE**
  * *Fix:* When network checks are enabled, query CrossRef / DataCite; if HTTP 404 is returned, flag as `HIGH` severity finding (`academic_doi_not_found`). When network checks are disabled, explicitly report status as `"not performed (network checks disabled)"` and restrict the document from unqualified `LOW` risk without verified citations.

---

### 8. `T13_doi_title_mismatch.pdf`
* **What was done:** A research paper attaches a valid real DOI (`10.1038/nature12373`) to a completely unrelated fake title (`"Quantum Neural Synthesis of Atmospheric Carbon"`).
* **Which check should have caught it:** `AcademicDoiCheck`.
* **Why it was missed:** In offline mode (`ENABLE_NETWORK_CHECKS=false`), CrossRef metadata resolution was skipped.
* **Classification:** **FIXABLE**
  * *Fix:* When network checks are active, resolve the DOI metadata and calculate title similarity using fuzzy matching. If similarity $< 40\%$, flag as `HIGH` severity finding (`academic_doi_title_mismatch`). In offline mode, clearly mark as unverified.

---

## 3. Summary of Categories & Strategy

| Fixture | Issue Description | Classification | Action Plan |
|---|---|---|---|
| **T03** | Math mark edited 85->95, total inconsistent | **FIXABLE** | Improve mark table and percentage extraction in `consistency.py`. |
| **T05** | Cloned seal region (copy-move) | **FIXABLE** | Multi-scale perceptual hash / feature block matching in `image_weak_signals.py`. |
| **T06a** | Unsigned PDF text layer rewritten | **FIXABLE + LIMITED** | Add PDF trailer `/ID` divergence detection in `file_meta.py` + apply Limited Analysis. |
| **T08a** | Percentage edited, laundered JPEG | **FIXABLE + LIMITED** | Improve percentage regex + classify recompressed JPEG as Limited Analysis. |
| **T08b** | Consistent marks edited, laundered JPEG | **NOT DETECTABLE** | Classify as **LOW RISK (LIMITED ANALYSIS) / INCONCLUSIVE**. |
| **T02** | Entire marksheet forged consistently | **NOT DETECTABLE** | Classify as **LOW RISK (LIMITED ANALYSIS) / INCONCLUSIVE** without template/signature. |
| **T12** | Fake DOI | **FIXABLE** | Provide configurable live CrossRef check + mocked testing + explicit offline status. |
| **T13** | Real DOI with mismatched title | **FIXABLE** | Check title similarity against CrossRef metadata when network enabled. |

---

## 4. Implementation Rules for "Limited Analysis" State (Task 1c)
When a document is evaluated with zero tampering findings:
1. If the document is an image (`.png`, `.jpg`, `.jpeg`) with:
   - No EXIF camera metadata, AND
   - No digital cryptographic signature, AND
   - No matching genuine template or reference document,
2. **It must NEVER be labeled plain `LOW RISK`**.
3. It must be assigned:
   - `risk_level: "LOW"` with `analysis_limitation: "LIMITED_ANALYSIS"`, or an explicit display verdict **`LOW RISK (LIMITED ANALYSIS)`** / **`INCONCLUSIVE`**.
   - `confidence` capped to at most **0.35** (never claiming high confidence).
   - Trust ladder strictly capped at **`L0`** or **`L1 (Limited)`** with explicit explanation: *"No tampering signals were found, but this file type cannot reliably reveal edits."*
   - Evidence Passport schema updated to sign and reflect `analysis_limitation`.
   - Frontend and PDF reports updated to clearly render the Limited Analysis warning badge.
