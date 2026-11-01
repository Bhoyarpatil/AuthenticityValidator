"""Internal chronological and data consistency check (P4)."""
import re
from datetime import datetime
from typing import Any

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity

DATE_PATTERNS = [
    r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b",       # DD/MM/YYYY or MM/DD/YYYY
    r"\b(\d{4})[/-](\d{1,2})[/-](\d{1,2})\b",       # YYYY-MM-DD
]


def extract_dates_with_context(text: str) -> list[dict[str, Any]]:
    """Extract dates along with their surrounding context keyword."""
    results = []
    lines = text.splitlines()

    for line in lines:
        lower_line = line.lower()
        for pat in DATE_PATTERNS:
            for match in re.finditer(pat, line):
                date_str = match.group(0)
                # Try parsing as DD/MM/YYYY or YYYY-MM-DD
                dt = None
                for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%m/%d/%Y"):
                    try:
                        dt = datetime.strptime(date_str, fmt)
                        break
                    except ValueError:
                        pass

                if dt:
                    # Determine context
                    role = "unknown"
                    if any(k in lower_line for k in ["issue", "issued", "दिनांक", "जारी"]):
                        role = "issue"
                    elif any(k in lower_line for k in ["expiry", "valid", "expire", "समाप्ती"]):
                        role = "expiry"
                    elif any(k in lower_line for k in ["birth", "dob", "जन्म"]):
                        role = "dob"
                    elif any(k in lower_line for k in ["graduat", "passing", "complete", "उत्तीर्ण"]):
                        role = "graduation"

                    results.append({"date": dt, "raw": date_str, "role": role, "line": line.strip()})
    return results


class InternalConsistencyCheck(BaseCheck):
    """Verifies chronological logic and formatting consistency across document fields (P4)."""

    id = "consistency"
    name = "Internal Consistency Analysis"
    category = "consistency"
    weight = 1.2
    applies_to = ["*"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        full_text = bundle.full_text

        # 1. Chronological Date Checks
        extracted_dates = extract_dates_with_context(full_text)
        issue_dates = [d for d in extracted_dates if d["role"] == "issue"]
        expiry_dates = [d for d in extracted_dates if d["role"] == "expiry"]
        dob_dates = [d for d in extracted_dates if d["role"] == "dob"]

        # Check Issue vs Expiry
        for iss in issue_dates:
            for exp in expiry_dates:
                if exp["date"] < iss["date"]:
                    findings.append(
                        self.create_finding(
                            "expiry_before_issue",
                            "Chronological Paradox: Expiry Precedes Issue Date",
                            Severity.HIGH,
                            f"Expiry date ({exp['raw']}) occurs before issue date ({iss['raw']}). "
                            "This represents an internal logical contradiction.",
                            metadata={"issue": iss["raw"], "expiry": exp["raw"]}
                        )
                    )

        # Check DOB vs Issue
        for dob in dob_dates:
            for iss in issue_dates:
                if iss["date"] <= dob["date"]:
                    findings.append(
                        self.create_finding(
                            "issue_before_dob",
                            "Chronological Paradox: Document Issued Before Birth",
                            Severity.HIGH,
                            f"Issue date ({iss['raw']}) is earlier than date of birth ({dob['raw']}).",
                            metadata={"issue": iss["raw"], "dob": dob["raw"]}
                        )
                    )

        # 2. Check for Future Issue Dates (e.g., certificate dated in 2035)
        now = datetime.now()
        for iss in issue_dates:
            if iss["date"].year > now.year + 1:
                findings.append(
                    self.create_finding(
                        "future_issue_date",
                        "Anomalous Future Issue Date",
                        Severity.MEDIUM,
                        f"Document claims issue date in the future ({iss['raw']}).",
                        metadata={"issue": iss["raw"]}
                    )
                )

        if not findings:
            findings.append(
                self.create_finding(
                    "consistency_pass",
                    "Internal Consistency Satisfied",
                    Severity.INFO,
                    "No chronological or structural field paradoxes detected.",
                )
            )

        return findings
