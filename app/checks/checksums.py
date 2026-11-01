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


class ChecksumForensicsCheck(BaseCheck):
    """Forensic check validating mathematical checksums embedded in document identifiers."""

    id = "checksums"
    name = "Checksum Forensics"
    category = "integrity"
    weight = 1.5
    applies_to = ["*"]

    def run(self, bundle: DocumentBundle, context: dict[str, Any]) -> list[Finding]:
        findings: list[Finding] = []
        full_text = bundle.full_text

        # 1. Look for 12-digit identification numbers (Verhoeff)
        twelve_digits = re.findall(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b", full_text)
        for raw_num in twelve_digits:
            clean = re.sub(r"\D", "", raw_num)
            if len(clean) == 12:
                if not validate_verhoeff(clean):
                    findings.append(
                        self.create_finding(
                            f"verhoeff_fail_{clean[-4:]}",
                            "Verhoeff Checksum Validation Failed",
                            Severity.HIGH,
                            f"12-digit identifier ending in '{clean[-4:]}' failed the mathematical Verhoeff "
                            "checksum test. This is an invalid, fabricated, or mistyped identifier.",
                            metadata={"last_four": clean[-4:]}
                        )
                    )
                else:
                    findings.append(
                        self.create_finding(
                            f"verhoeff_pass_{clean[-4:]}",
                            "Verhoeff Checksum Validated",
                            Severity.INFO,
                            f"12-digit identifier ending in '{clean[-4:]}' satisfies the Verhoeff checksum algorithm.",
                            metadata={"last_four": clean[-4:]}
                        )
                    )

        # 2. Look for 15-character GSTINs
        gstins = re.findall(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}\b", full_text)
        for gstin in gstins:
            if not validate_gstin(gstin):
                findings.append(
                    self.create_finding(
                        f"gstin_fail_{gstin[:2]}",
                        "GSTIN Checksum Validation Failed",
                        Severity.HIGH,
                        f"GST identification number '{gstin}' failed standard modulo-36 check digit validation.",
                    )
                )
            else:
                findings.append(
                    self.create_finding(
                        f"gstin_pass_{gstin[:2]}",
                        "GSTIN Checksum Validated",
                        Severity.INFO,
                        f"GSTIN '{gstin}' passed modulo-36 checksum verification.",
                    )
                )

        return findings
