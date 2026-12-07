"""Document enrichment: OCR (only where native text is missing), field extraction and type classification.

This runs ONCE per bundle, BEFORE any check, for the uploaded document and for the optional reference, so that every
check (consistency, checksums, reference comparison, template matching ...) sees the same extracted text.
"""
import re
from typing import Any

from app.core.ocr import ocr_image, tesseract_info
from app.models.page import DocumentBundle

MAX_OCR_PAGES = 10
MIN_NATIVE_CHARS = 20  # pages with fewer native characters are treated as scanned/image pages

# --------------------------------------------------------------------------------------------
# Field label vocabulary (English / Hindi / Marathi).  Order matters: first match wins per line.
# --------------------------------------------------------------------------------------------
FIELD_LABELS: list[tuple[str, str]] = [
    ("dob", r"date\s+of\s+birth|birth\s+date|d\.?o\.?b\.?|जन्म\s*(?:तारीख|तिथि|दिनांक|तिथी)"),
    ("expiry_date", r"valid\s+(?:up\s*to|upto|till|until|thru)|expiry\s+date|date\s+of\s+expiry|expires?\s+on"),
    ("issue_date", r"date\s+of\s+issue|issue\s+date|issued\s+on|date\s+issued|dated|जारी\s*दिनांक|दिनांक"),
    ("name", r"(?:student|candidate|holder|employee|full|applicant|beneficiary)?\s*name|विद्यार्थ्याचे\s*नाव|अभ्यर्थी\s*का\s*नाम|नाव|नाम"),
    ("total_marks", r"grand\s+total|total\s+marks|marks\s+obtained|total|एकूण|कुल"),
    ("percentage", r"percentage|percent|%|टक्केवारी|प्रतिशत"),
    ("id_number", r"(?:roll|reg(?:istration)?|enrol+ment|seat|certificate|serial|invoice|receipt|id|ref(?:erence)?)\s*"
                  r"(?:no\.?|number|id|#)|aadhaar|aadhar|uid|pan|gstin|अनुक्रमांक|नोंदणी\s*क्रमांक|क्रमांक|आधार|पॅन"),
]
_LABEL_RES = [(cat, re.compile(rf"^\s*(?:{pat})\s*[:\-–=]?\s*(.+)$", re.IGNORECASE)) for cat, pat in FIELD_LABELS]
_RE_COLON_ROW = re.compile(r"^\s*([^:\n]{2,40}?)\s*:\s*(.+?)\s*$")
_RE_TABLE_ROW = re.compile(r"^\s*([^\d:|\n]{2,40}?)[\s|]{1,}(\d[\d.,/ %|]*)\s*$")

# --------------------------------------------------------------------------------------------
# Document type classification
# --------------------------------------------------------------------------------------------
TYPE_KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "marksheet": [
        ("mark sheet", 3), ("marksheet", 3), ("statement of marks", 3), ("marks obtained", 2), ("maximum marks", 2),
        ("max marks", 2), ("subject", 1), ("percentage", 1), ("grade", 1), ("result", 1), ("गुणपत्रिका", 3),
        ("गुणपत्रक", 3), ("विषय", 1), ("एकूण", 1), ("अंक", 1), ("board", 1), ("seat no", 1),
    ],
    "fee_receipt": [
        ("fee receipt", 3), ("receipt no", 2), ("amount paid", 3), ("amount received", 2), ("fees", 1), ("receipt", 2),
        ("payment", 1), ("cashier", 1), ("tuition", 1), ("received with thanks", 2), ("पावती", 3), ("शुल्क", 2),
        ("रक्कम", 1), ("mode of payment", 2),
    ],
    "certificate": [
        ("this is to certify", 3), ("hereby certif", 3), ("certificate of", 3), ("awarded", 1), ("degree", 1),
        ("diploma", 1), ("convocation", 1), ("प्रमाणपत्र", 3), ("पदवी", 1), ("प्रमाणित", 2), ("completion", 1),
    ],
    "invoice": [
        ("tax invoice", 3), ("invoice", 2), ("bill to", 2), ("hsn", 2), ("qty", 1), ("unit price", 2),
        ("subtotal", 1), ("cgst", 2), ("sgst", 2), ("gstin", 1),
    ],
    "experience_letter": [
        ("experience letter", 3), ("experience certificate", 3), ("employment", 1), ("designation", 1),
        ("relieved", 2), ("worked", 1), ("joined", 1), ("employee", 1),
    ],
    "id_card": [
        ("identity card", 3), ("id card", 3), ("permanent account", 2), ("aadhaar", 2), ("आधार", 2), ("पॅन", 1),
    ],
}


def classify_document(text: str) -> tuple[str, dict[str, int]]:
    """Keyword-score classification. Returns (type or 'unknown', per-type scores)."""
    low = text.lower()
    scores = {t: sum(w for kw, w in kws if kw in low) for t, kws in TYPE_KEYWORDS.items()}
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0
    if best_score < 3 or best_score - second_score < 2:
        return "unknown", scores
    return best, scores


def norm_label(label: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F]+", " ", label.lower()).strip()


def extract_fields(text: str) -> tuple[dict[str, list[str]], list[dict[str, str]]]:
    """Return (categorised fields, generic label/value rows) from document text."""
    fields: dict[str, list[str]] = {}
    rows: list[dict[str, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if len(line) < 3 or line.startswith("--- Page"):
            continue
        for cat, rx in _LABEL_RES:
            m = rx.match(line)
            if m:
                value = m.group(1).strip()[:80]
                if value and value not in fields.setdefault(cat, []):
                    fields[cat].append(value)
                break
        m = _RE_COLON_ROW.match(line) or _RE_TABLE_ROW.match(line)
        if m:
            label, value = norm_label(m.group(1)), m.group(2).strip()
            if label and value:
                rows.append({"label": label, "value": value})
    return fields, rows


def _ocr_bundle(bundle: DocumentBundle) -> dict[str, Any]:
    avail, _ = tesseract_info()
    needs = [p for p in bundle.pages if p.image is not None and len(p.text.strip()) < MIN_NATIVE_CHARS]
    if not needs:
        return {"status": "not_needed", "pages": 0}
    if not avail:
        return {"status": "unavailable", "pages": 0, "pages_needing_ocr": len(needs)}
    done, errors, confs, lang = 0, [], [], ""
    for page in needs[:MAX_OCR_PAGES]:
        res = ocr_image(page.image)
        page.ocr_attempted = True
        lang = res.language or lang
        if res.error:
            page.ocr_error = res.error
            errors.append(res.error)
            continue
        page.ocr_text = res.text
        page.ocr_words = res.words
        done += 1
        if res.mean_confidence is not None:
            confs.append(res.mean_confidence)
    status = "performed" if done == len(needs) else ("partial" if done else "failed")
    if len(needs) > MAX_OCR_PAGES and status == "performed":
        status = "partial"
    return {
        "status": status, "pages": done, "pages_needing_ocr": len(needs), "language": lang,
        "mean_confidence": (sum(confs) / len(confs)) if confs else None,
        "errors": sorted(set(errors)),
    }


RELIABLE_OCR_CONFIDENCE = 90.0


def token_reliability(bundle: DocumentBundle, tokens: list[str]) -> float | None:
    """How much can we trust that `tokens` were read correctly?

    Returns None when every token appears in the document's native (digital) text layer – fully reliable.
    Otherwise returns the lowest Tesseract word confidence among OCR words containing the tokens
    (0.0 when a token cannot be located in the OCR output, e.g. split across words).
    """
    native = "\n".join(p.text for p in bundle.pages)
    pending = [t for t in tokens if t and t not in native]
    if not pending:
        return None
    lowest = 100.0
    for tok in pending:
        found = [w["conf"] for p in bundle.pages for w in p.ocr_words if tok in w["text"]]
        if not found:
            return 0.0
        lowest = min(lowest, min(found))
    return lowest


def is_reliable(reliability: float | None) -> bool:
    """True when text is native or OCR word confidence is high enough to support a HIGH-severity finding."""
    return reliability is None or reliability >= RELIABLE_OCR_CONFIDENCE


def enrich_bundle(bundle: DocumentBundle) -> None:
    """OCR + field extraction + classification (idempotent)."""
    if bundle.metadata.get("enriched"):
        return
    bundle.metadata["ocr"] = _ocr_bundle(bundle)
    text = bundle.full_text
    fields, rows = extract_fields(text)
    doc_type, scores = classify_document(text)
    bundle.metadata["extracted_fields"] = fields
    bundle.metadata["label_values"] = rows
    bundle.metadata["doc_type"] = doc_type
    bundle.metadata["doc_type_scores"] = scores
    bundle.metadata["enriched"] = True
