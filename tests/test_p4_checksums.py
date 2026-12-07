"""Unit tests for Verhoeff, Luhn, and GSTIN checksum algorithms (P4)."""
from app.checks.checksums import (
    generate_verhoeff_check_digit,
    validate_gstin,
    validate_luhn,
    validate_verhoeff,
)


def test_verhoeff_algorithm():
    """Verify Verhoeff checksum calculation and verification from mathematical specification."""
    # Test known valid Verhoeff numbers
    # Number: 236 -> check digit is 3 -> 2363 is valid
    assert generate_verhoeff_check_digit("236") == 3
    assert validate_verhoeff("2363") is True
    assert validate_verhoeff("2364") is False  # Single digit error

    # Known Indian Aadhaar-like numbers
    base_id = "12345678901"
    check = generate_verhoeff_check_digit(base_id)
    full_id = f"{base_id}{check}"
    assert validate_verhoeff(full_id) is True

    # Transposition error detection (e.g. adjacent digits swapped)
    transposed = "12345678910" + str(check)
    assert validate_verhoeff(transposed) is False


def test_luhn_algorithm():
    """Verify Luhn mod-10 algorithm for payment identifiers."""
    # Known valid test card
    valid_card = "49927398716"
    assert validate_luhn(valid_card) is True

    # Tampered card
    invalid_card = "49927398717"
    assert validate_luhn(invalid_card) is False


def test_gstin_checksum():
    """Verify Indian GSTIN modulo-36 checksum validation."""
    # Known valid standard format GSTIN: 22AAAAA0000A1ZC
    assert validate_gstin("22AAAAA0000A1ZC") is True
    # Invalid check digit
    assert validate_gstin("22AAAAA0000A1Z9") is False
    # Malformed length
    assert validate_gstin("22AAAAA0000") is False


def test_verhoeff_context_scoping():
    """Verify Verhoeff is scoped to Aadhaar-like context and ignores generic 12-digit numbers."""
    from app.checks.checksums import ChecksumForensicsCheck
    from app.models.page import DocumentBundle, Page

    check = ChecksumForensicsCheck()

    def make_bundle(text):
        return DocumentBundle(
            raw_bytes=b"", filename="doc.txt", extension=".txt", mime_type="text/plain",
            sha256="abc", file_size_bytes=10,
            pages=[Page(page_number=1, width=100, height=100, text=text)]
        )

    # 1. Valid Aadhaar passes (4-4-4 format)
    b_valid_aadhaar = make_bundle("Aadhaar No: 4729 1836 4053")
    f_valid = check.run(b_valid_aadhaar, {})
    assert any(f.id.startswith("checksums_verhoeff_pass") for f in f_valid)

    # 2. Aadhaar with one digit changed fails (HIGH finding)
    b_invalid_aadhaar = make_bundle("Aadhaar: 4729 1836 4054")
    f_invalid = check.run(b_invalid_aadhaar, {})
    assert any(f.id.startswith("checksums_verhoeff_fail") and f.severity.value == "HIGH" for f in f_invalid)

    # 3. 12-digit enrollment / student ID does NOT cause a HIGH finding (G06 case)
    b_enrollment = make_bundle("HILLVIEW COLLEGE - IDENTITY CARD\nStudent Name: Rahul Menon\nStudent ID: 202300451289")
    f_enrollment = check.run(b_enrollment, {})
    assert not any(f.severity.value == "HIGH" for f in f_enrollment)
    assert not any("verhoeff_fail" in f.id for f in f_enrollment)

