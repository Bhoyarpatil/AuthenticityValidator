"""Standard checksum algorithms (Verhoeff, Luhn, GSTIN) (P4)."""
import re
from typing import Any

from app.checks.base import BaseCheck
from app.models.page import DocumentBundle
from app.models.schemas import Finding, Severity

# =========================================================================
# Verhoeff Algorithm Tables (D5 Dihedral Group)
# =========================================================================
VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]

VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]

VERHOEFF_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def validate_verhoeff(num_str: str) -> bool:
    """Validate a numeric string containing a Verhoeff check digit at the end."""
    digits = [int(c) for c in str(num_str) if c.isdigit()]
    if not digits:
        return False

    c = 0
    # Process from right to left (check digit is at index 0)
    for i, item in enumerate(reversed(digits)):
        c = VERHOEFF_D[c][VERHOEFF_P[i % 8][item]]
    return c == 0


def generate_verhoeff_check_digit(num_str: str) -> int:
    """Generate the Verhoeff check digit for a string of digits."""
    digits = [int(c) for c in str(num_str) if c.isdigit()]
    c = 0
    for i, item in enumerate(reversed(digits)):
        c = VERHOEFF_D[c][VERHOEFF_P[(i + 1) % 8][item]]
    return VERHOEFF_INV[c]


# =========================================================================
# Luhn Algorithm (Mod 10)
# =========================================================================
def validate_luhn(card_number_str: str) -> bool:
    """Validate a numeric string using the Luhn mod-10 algorithm."""
    digits = [int(c) for c in str(card_number_str) if c.isdigit()]
    if len(digits) < 2:
        return False

    total = 0
    reverse_digits = digits[::-1]
    for i, d in enumerate(reverse_digits):
        if i % 2 == 1:
            doubled = d * 2
            total += doubled - 9 if doubled > 9 else doubled
        else:
            total += d
    return total % 10 == 0


# =========================================================================
# GSTIN Checksum Algorithm
# =========================================================================
GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def validate_gstin(gstin_str: str) -> bool:
    """Validate 15-character Indian Goods and Services Tax Identification Number."""
    clean = gstin_str.strip().upper()
    if len(clean) != 15:
        return False
    if not re.match(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$", clean):
        return False

    factor = 1
    total = 0
    for i in range(14):
        c = clean[i]
        code = GSTIN_CHARS.index(c)
        digit = code * factor
        factor = 1 if factor == 2 else 2
        total += (digit // 36) + (digit % 36)

    check_code = (36 - (total % 36)) % 36
    expected_char = GSTIN_CHARS[check_code]
    return clean[-1] == expected_char


from app.core.enrichment import is_reliable, token_reliability  # noqa: E402

# A 12-digit number is only treated as a Verhoeff-protected identifier (Aadhaar-style) when it is printed in
# 4-4-4 groups, or when its label explicitly indicates an Aadhaar / UID number. Generic 12-digit numbers
# (student IDs, enrollment numbers, phone numbers, invoice/transaction numbers) are NOT checksum-protected
# and must never trigger HIGH findings.
_RE_GROUPED_12 = re.compile(r"(?<!\d)(\d{4})[ -](\d{4})[ -](\d{4})(?!\d)")
_RE_PLAIN_12 = re.compile(r"(?<!\d)(\d{12})(?!\d)")
_AADHAAR_LABEL = re.compile(r"(aadhaar|aadhar|uidai|\buid\b|आधार)", re.IGNORECASE)
_GENERIC_ID_LABEL = re.compile(r"(enrol+ment|registration\s+id|reg\.?\s+id|student\s+id|employee\s+id|\bid\s*(?:no|number)|\bid\s*:)", re.IGNORECASE)
_NOT_ID_LABEL = re.compile(
    r"(invoice|receipt|order|phone|mobile|tel\b|contact|account|a/c|txn|transaction|utr|ref|cheque|barcode)",
    re.IGNORECASE)
_RE_GSTIN = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}\b")


class ChecksumForensicsCheck(BaseCheck):
    """Forensic check validating mathematical checksums embedded in document identifiers."""

    id = "checksums"
    name = "Checksum Forensics"
    category = "integrity"
    weight = 1.5
    applies_to = ["*"]
    priority = 40

    def _candidate_ids(self, text: str) -> list[str]:
        found: list[str] = []
        for line in text.splitlines():
            # 1. Any 12-digit number formatted as 4-4-4 (Aadhaar standard format)
            for m in _RE_GROUPED_12.finditer(line):
                found.append("".join(m.groups()))
            # 2. Plain 12-digit number ONLY if explicitly labeled as Aadhaar/UID
            if _AADHAAR_LABEL.search(line) and not _NOT_ID_LABEL.search(line):
                for m in _RE_PLAIN_12.finditer(line):
                    if m.group(1) not in found:
                        found.append(m.group(1))
        return [c for c in found if c[0] not in "01" and len(set(c)) > 1]

    def _generic_long_numbers(self, text: str, excluded: list[str]) -> list[str]:
        """Find other long numbers (enrollment, student ID, registration) to report as INFO at most."""
        others: list[str] = []
        for line in text.splitlines():
            if _GENERIC_ID_LABEL.search(line) and not _AADHAAR_LABEL.search(line) and not _NOT_ID_LABEL.search(line):
                for m in _RE_PLAIN_12.finditer(line):
                    num = m.group(1)
                    if num not in excluded and num not in others:
                        others.append(num)
        return others

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        full_text = bundle.full_text
        evaluated = context.setdefault("consistency_evaluated", [])

        candidate_ids = self._candidate_ids(full_text)
        for clean in candidate_ids:
            rel = token_reliability(bundle, [clean[:4], clean[4:8], clean[8:]]) if bundle.text_is_ocr else None
            if not validate_verhoeff(clean):
                reliable = is_reliable(rel)
                findings.append(self.create_finding(
                    f"verhoeff_fail_{clean[-4:]}", "Verhoeff Checksum Validation Failed",
                    Severity.HIGH if reliable else Severity.MEDIUM,
                    f"12-digit identifier ending in '{clean[-4:]}' failed the mathematical Verhoeff checksum "
                    "test. This indicates a mistyped, altered or fabricated identifier."
                    + ("" if reliable else " (Read by OCR with low confidence - may be a misread digit; verify manually.)"),
                    metadata={"last_four": clean[-4:], "ocr_confidence": rel},
                ))
            else:
                if "checksum" not in evaluated:
                    evaluated.append("checksum")
                findings.append(self.create_finding(
                    f"verhoeff_pass_{clean[-4:]}", "Verhoeff Checksum Validated", Severity.INFO,
                    f"12-digit identifier ending in '{clean[-4:]}' satisfies the Verhoeff checksum algorithm. "
                    "(This only shows the number is well-formed, not that it was issued to this person.)",
                    metadata={"last_four": clean[-4:], "evaluated": True},
                ))

        # Report non-Aadhaar long identifiers as INFO at most without Verhoeff failure
        for other_num in self._generic_long_numbers(full_text, candidate_ids):
            findings.append(self.create_finding(
                f"identifier_detected_{other_num[-4:]}", "Document Identifier Detected", Severity.INFO,
                f"12-digit identifier ending in '{other_num[-4:]}' detected (non-checksum identifier).",
                metadata={"last_four": other_num[-4:], "evaluated": True},
            ))

        for gstin in sorted(set(_RE_GSTIN.findall(full_text))):
            rel = token_reliability(bundle, [gstin]) if bundle.text_is_ocr else None
            if not validate_gstin(gstin):
                reliable = is_reliable(rel)
                findings.append(self.create_finding(
                    f"gstin_fail_{gstin[:2]}", "GSTIN Checksum Validation Failed",
                    Severity.HIGH if reliable else Severity.MEDIUM,
                    f"GST identification number '{gstin}' failed standard modulo-36 check digit validation.",
                ))
            else:
                if "checksum" not in evaluated:
                    evaluated.append("checksum")
                findings.append(self.create_finding(
                    f"gstin_pass_{gstin[:2]}", "GSTIN Checksum Validated", Severity.INFO,
                    f"GSTIN '{gstin}' passed modulo-36 checksum verification.",
                    metadata={"evaluated": True},
                ))
        return findings
