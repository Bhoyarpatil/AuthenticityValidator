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
