"""Internal chronological, arithmetic and data consistency check (P4)."""
import re
from datetime import datetime, timedelta
from typing import Any

from app.checks.base import BaseCheck
from app.core.enrichment import is_reliable, token_reliability
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity

_MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
DATE_PATTERNS = [
    r"\b\d{1,2}[/-]\d{1,2}[/-]\d{4}\b",                                  # DD/MM/YYYY or MM/DD/YYYY
    r"\b\d{4}[/-]\d{1,2}[/-]\d{1,2}\b",                                  # YYYY-MM-DD
    rf"\b\d{{1,2}}[ \-.]+(?:{_MONTHS})[a-z]*\.?[ ,\-.]+\d{{4}}\b",        # 10 June 2030 / 10-Jun-2030
    rf"\b(?:{_MONTHS})[a-z]*\.?[ ]+\d{{1,2}},?[ ]+\d{{4}}\b",             # June 10, 2030
]
_DATE_FORMATS = (
    "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y",
    "%d %B %Y", "%d %b %Y", "%d-%b-%Y", "%d-%B-%Y", "%B %d, %Y", "%b %d, %Y", "%B %d %Y", "%b %d %Y",
)

_SUBJECT_ROW = re.compile(
    r"^\s*([A-Za-z\u0900-\u097F][A-Za-z\u0900-\u097F .&/()'-]{2,40}?)[\s|:]+"
    r"(\d{1,3}(?:\.\d+)?)[\s|/]+(\d{1,3}(?:\.\d+)?)\s*(?:[A-Za-z][+]?)?\s*$"
)
_SUBJECT_OBT_ROW = re.compile(
    r"^\s*([A-Za-z\u0900-\u097F][A-Za-z\u0900-\u097F .&/()'-]{2,40}?)[\s|:]+"
    r"(\d{1,3}(?:\.\d+)?)\s*(?:[A-Za-z][+]?)?\s*$"
)
_TOTAL_SINGLE = re.compile(
    r"^\s*([A-Za-z\u0900-\u097F][A-Za-z\u0900-\u097F .&/()'-]{1,40}?)[\s|:]+(\d{1,4}(?:\.\d+)?)\s*$"
)
_PCT_LABEL = re.compile(r"(?i)(?:\bpercentage|\bpercent\b|टक्केवारी|प्रतिशत)\s*[:=\-]?\s*(.*)$")
_TOTAL_WORDS = ("total", "grand total", "एकूण", "कुल")
_SKIP_LABEL_WORDS = ("percentage", "percent", "result", "grade", "rank", "cgpa", "sgpa", "year", "class", "roll", "seat", "subject", "obtained", "maximum", "marks", "प्रतिशत", "टक्केवारी", "दिनांक", "तारीख", "date")


def parse_date(date_str: str) -> datetime | None:
    cleaned = re.sub(r"\s+", " ", date_str.strip().replace("Sept", "Sep").replace(".", " ").strip())
    cleaned = re.sub(r"\s+", " ", cleaned)
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return None


def extract_dates_with_context(text: str) -> list[dict[str, Any]]:
    """Extract dates along with the semantic role implied by the surrounding line."""
    results: list[dict[str, Any]] = []
    for line in text.splitlines():
        low = line.lower()
        if any(k in low for k in ("birth", "dob", "जन्म")):
            role = "dob"
        elif any(k in low for k in ("expiry", "valid", "expire", "समाप्ती")):
            role = "expiry"
        elif any(k in low for k in ("issue", "issued", "dated", "दिनांक", "जारी")):
            role = "issue"
        elif any(k in low for k in ("graduat", "passing", "complete", "उत्तीर्ण")):
            role = "graduation"
        else:
            role = "unknown"
        line_dates = []
        for pat in DATE_PATTERNS:
            for match in re.finditer(pat, line, flags=re.IGNORECASE):
                dt = parse_date(match.group(0))
                if dt:
                    line_dates.append({"date": dt, "raw": match.group(0), "role": role,
                                       "line": line.strip(), "pos": match.start()})
        results.extend(sorted(line_dates, key=lambda d: d["pos"]))
    return results


def _to_number(text: str) -> float:
    return float(text)


class InternalConsistencyCheck(BaseCheck):
    """Verifies chronological logic and arithmetic consistency across document fields (P4)."""

    id = "consistency"
    name = "Internal Consistency Analysis"
    category = "consistency"
    weight = 1.2
    applies_to = ["*"]
    priority = 30

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        evaluated: list[str] = context.setdefault("consistency_evaluated", [])
        full_text = bundle.full_text

        if len(full_text.strip()) < 30:
            findings.append(self.create_finding(
                "nothing_evaluable", "Internal Consistency: Not Evaluable", Severity.INFO,
                "No readable text was available, so dates and figures could NOT be checked for consistency.",
                metadata={"not_performed": True},
            ))
            return findings

        self._check_dates(bundle, full_text, findings, evaluated)
        self._check_marks_arithmetic(bundle, full_text, findings, evaluated)

        if not findings:
            if evaluated:
                findings.append(self.create_finding(
                    "consistency_pass", "Internal Consistency Satisfied", Severity.INFO,
                    f"No contradictions found in the aspects that could be evaluated ({', '.join(evaluated)}). "
                    "Aspects not present in the document were not evaluated.",
                    metadata={"evaluated": True, "aspects": list(evaluated)},
                ))
            else:
                findings.append(self.create_finding(
                    "nothing_evaluable", "Internal Consistency: Nothing To Evaluate", Severity.INFO,
                    "The document text contains no recognisable dates or mark tables, so internal consistency "
                    "could NOT be evaluated.",
                    metadata={"not_performed": True},
                ))
        elif evaluated:
            # Failures found: still record what was evaluated (used for transparency only).
            pass
        return findings

    # ------------------------------------------------------------------ dates
    def _severity(self, bundle: DocumentBundle, tokens: list[str]) -> tuple[Severity, str]:
        rel = token_reliability(bundle, tokens)
        if is_reliable(rel):
            return Severity.HIGH, ""
        return Severity.MEDIUM, (" (Text was read by OCR with insufficient confidence for these values, "
                                 "so this is reported as a warning; please verify manually.)")

    def _check_dates(self, bundle: DocumentBundle, text: str, findings: list[Finding], evaluated: list[str]) -> None:
        dates = extract_dates_with_context(text)
        issue = [d for d in dates if d["role"] == "issue"]
        expiry = [d for d in dates if d["role"] == "expiry"]
        dob = [d for d in dates if d["role"] == "dob"]
        now = datetime.now()

        if issue or expiry or dob:
            evaluated.append("dates")

        for iss in issue:
            for exp in expiry:
                if exp["date"] < iss["date"]:
                    sev, note = self._severity(bundle, [iss["raw"], exp["raw"]])
                    findings.append(self.create_finding(
                        "expiry_before_issue", "Chronological Paradox: Expiry Precedes Issue Date", sev,
                        f"Expiry date ({exp['raw']}) occurs before issue date ({iss['raw']}). "
                        f"This is an internal logical contradiction.{note}",
                        metadata={"issue": iss["raw"], "expiry": exp["raw"]},
                    ))
        for b in dob:
            for iss in issue:
                if iss["date"] <= b["date"]:
                    sev, note = self._severity(bundle, [iss["raw"], b["raw"]])
                    findings.append(self.create_finding(
                        "issue_before_dob", "Chronological Paradox: Document Issued Before Birth", sev,
                        f"Issue date ({iss['raw']}) is earlier than date of birth ({b['raw']}).{note}",
                        metadata={"issue": iss["raw"], "dob": b["raw"]},
                    ))
            if b["date"] > now:
                sev, note = self._severity(bundle, [b["raw"]])
                findings.append(self.create_finding(
                    "dob_in_future", "Impossible Date of Birth In The Future", sev,
                    f"Date of birth ({b['raw']}) is in the future.{note}",
                    metadata={"dob": b["raw"]},
                ))
        for iss in issue:
            if iss["date"] > now + timedelta(days=1):
                sev = Severity.MEDIUM  # post-dating can be administrative; never a hard rule
                findings.append(self.create_finding(
                    "future_issue_date", "Anomalous Future Issue Date", sev,
                    f"Document claims an issue date in the future ({iss['raw']}).",
                    metadata={"issue": iss["raw"]},
                ))

        # "from <date> to <date>" periods
        for m in re.finditer(r"(?i)from\s+(.{6,20}?)\s+(?:to|until|till)\s+(.{6,20}?)(?:[.,;]|$|\s)", text):
            d1, d2 = parse_date(m.group(1).strip()), parse_date(m.group(2).strip())
            if d1 and d2:
                if "period" not in evaluated:
                    evaluated.append("period")
                if d2 < d1:
                    sev, note = self._severity(bundle, [m.group(1).strip(), m.group(2).strip()])
                    findings.append(self.create_finding(
                        "period_reversed", "Chronological Paradox: Period Ends Before It Starts", sev,
                        f"Period from {m.group(1).strip()} to {m.group(2).strip()} ends before it begins.{note}",
                    ))

    # ------------------------------------------------------------------ marks arithmetic
    @staticmethod
    def _parse_percentage_run(rest: str) -> tuple[str, list[float]]:
        """Classify the numeric run following a 'Percentage' label.

        Returns (kind, values): kind is 'single' (one clean value), 'spliced' (the run is a contiguous
        concatenation of >=2 DIFFERENT valid percentages, e.g. an edit written over the original), 'duplicate'
        (concatenation of identical values - an OCR double read), or 'none'.
        Only the contiguous run is analysed, so 'Percentage: 76.40 Aggregate 86.40' is not a splice.
        """
        m = re.match(r"[\d.,]+", rest.strip())
        if not m:
            return "none", []
        run = m.group(0).rstrip(".,")
        if re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?", run):
            return "single", [float(run.replace(",", "."))]
        if re.fullmatch(r"(?:\d{1,3}\.\d{1,2}){2,}", run):
            vals = [float(v) for v in re.findall(r"\d{1,3}\.\d{1,2}", run)]
            if all(0 <= v <= 100 for v in vals):
                return ("duplicate" if len(set(vals)) == 1 else "spliced"), vals
        return "none", []

    def _check_marks_arithmetic(
        self, bundle: DocumentBundle, text: str, findings: list[Finding], evaluated: list[str]
    ) -> None:
        subjects: list[tuple[str, str, str | None]] = []   # (name, obtained, maximum-or-None)
        total_obt_s: str | None = None
        total_max_s: str | None = None
        single_total: str | None = None                    # 'Total 500' - ambiguous: obtained or maximum
        pct_kind, pct_vals, pct_raw = "none", [], ""

        for line in text.splitlines():
            pm = _PCT_LABEL.search(line)
            if pm:
                kind, vals = self._parse_percentage_run(pm.group(1))
                if kind != "none":
                    pct_kind, pct_vals, pct_raw = kind, vals, pm.group(1).strip()[:24]

            m = _SUBJECT_ROW.match(line)
            if m:
                label = m.group(1).strip().lower()
                if any(label.startswith(t) or label == t for t in _TOTAL_WORDS):
                    total_obt_s, total_max_s = m.group(2), m.group(3)
                elif not any(w in label for w in _SKIP_LABEL_WORDS):
                    subjects.append((m.group(1).strip(), m.group(2), m.group(3)))
                continue

            m_tot = _TOTAL_SINGLE.match(line)
            if m_tot and any(m_tot.group(1).strip().lower().startswith(t) for t in _TOTAL_WORDS):
                single_total = m_tot.group(2)
                continue

            m_obt = _SUBJECT_OBT_ROW.match(line)
            if m_obt:
                label = m_obt.group(1).strip().lower()
                if not any(w in label for w in _SKIP_LABEL_WORDS) and not any(
                        label.startswith(t) for t in _TOTAL_WORDS):
                    subjects.append((m_obt.group(1).strip(), m_obt.group(2), None))

        if len(subjects) < 2:
            return

        sum_obt = sum(_to_number(s[1]) for s in subjects)
        have_subject_max = all(s[2] is not None for s in subjects)
        sum_max = sum(_to_number(s[2]) for s in subjects) if have_subject_max else None

        # Resolve the ambiguous single-number total row: obtained if it equals the subject sum, otherwise a
        # stated maximum when it is not below the subject sum, otherwise a (contradicting) obtained total.
        if single_total is not None and total_obt_s is None:
            st = _to_number(single_total)
            if abs(st - sum_obt) < 0.01:
                total_obt_s = single_total
            elif st >= sum_obt and total_max_s is None:
                total_max_s = single_total
            else:
                total_obt_s = single_total

        tokens = [s[1] for s in subjects] + [s[2] for s in subjects if s[2]]
        tokens += [t for t in (total_obt_s, total_max_s, single_total) if t]
        sev, note = self._severity(bundle, tokens)
        performed = False

        if have_subject_max:
            for name, obt, mx in subjects:
                if _to_number(obt) > _to_number(mx or "0"):
                    performed = True
                    findings.append(self.create_finding(
                        f"marks_exceed_max_{name[:12]}", "Marks Exceed Maximum Marks", sev,
                        f"'{name}' shows {obt} obtained out of {mx} maximum.{note}",
                    ))

        if total_obt_s is not None:
            performed = True
            tot_obt = _to_number(total_obt_s)
            if abs(sum_obt - tot_obt) > 0.01:
                findings.append(self.create_finding(
                    "marks_total_mismatch", "Marks Total Does Not Match Subject Marks", sev,
                    f"Subject marks add up to {sum_obt:g} but the document states a total of {tot_obt:g}.{note}",
                    metadata={"computed_total": sum_obt, "stated_total": tot_obt},
                ))
        if total_max_s is not None and sum_max is not None:
            performed = True
            if abs(sum_max - _to_number(total_max_s)) > 0.01:
                findings.append(self.create_finding(
                    "max_total_mismatch", "Maximum Marks Total Mismatch", sev,
                    f"Maximum marks of subjects add up to {sum_max:g} but the document states "
                    f"{_to_number(total_max_s):g}.{note}",
                ))

        # Expected percentage needs a KNOWN maximum (never assumed): subject column or a stated total maximum.
        known_max = sum_max if sum_max is not None else (_to_number(total_max_s) if total_max_s else None)
        expected = (sum_obt / known_max * 100.0) if known_max else None

        if pct_kind == "spliced":
            performed = True
            mismatch = expected is not None and any(abs(v - expected) > 0.6 for v in pct_vals)
            findings.append(self.create_finding(
                "spliced_percentage_digits", "Overlapping Digits In Percentage Field",
                sev if mismatch else Severity.MEDIUM,
                f"The percentage field holds {len(pct_vals)} different values written together "
                f"({' / '.join(f'{v:g}' for v in pct_vals)})"
                + (f", while the marks add up to {expected:.2f}%." if expected is not None else ".")
                + f" This pattern is typical of a number written over another.{note if mismatch else ''}",
                metadata={"values": pct_vals, "computed_percentage": expected},
            ))
        elif pct_kind == "duplicate":
            findings.append(self.create_finding(
                "percentage_duplicate_read", "Percentage Field Read Twice", Severity.INFO,
                f"The percentage field repeats the same value ('{pct_raw}'); treated as a duplicated read, not an edit.",
            ))
        elif pct_kind == "single" and expected is not None:
            performed = True
            if abs(expected - pct_vals[0]) > 0.6:
                findings.append(self.create_finding(
                    "percentage_mismatch", "Stated Percentage Inconsistent With Marks", sev,
                    f"Marks add up to {sum_obt:g}/{known_max:g} = {expected:.2f}% but the document states "
                    f"{pct_vals[0]:g}%.{note}",
                    metadata={"computed_percentage": expected, "stated_percentage": pct_vals[0]},
                ))

        if performed:
            evaluated.append("marks_arithmetic")
