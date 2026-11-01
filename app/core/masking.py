"""Data masking utilities for PII and sensitive identifiers (R6)."""
import re
from typing import Any

from app.config import settings

# 12-digit ID pattern (e.g., Aadhaar: 12 digits, optional spaces or hyphens)
RE_12DIGIT = re.compile(r"\b(\d{4})[\s-](\d{4})[\s-](\d{4})\b|\b(\d{8})(\d{4})\b")

# Indian PAN-like pattern (5 letters, 4 digits, 1 letter)
RE_PAN = re.compile(r"\b([A-Z]{5})(\d{4})([A-Z]{1})\b", re.IGNORECASE)

# Credit/Debit Card pattern (16 digits separated by space or hyphen)
RE_CARD = re.compile(r"\b(?:\d{4}[\s-]?){3}(\d{4})\b")

# Email address pattern
RE_EMAIL = re.compile(r"\b([a-zA-Z0-9_.+-])[a-zA-Z0-9_.+-]*@([a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)\b")


def mask_12digit_match(match: re.Match) -> str:
    """Mask a 12-digit ID preserving only the last 4 digits."""
    full = match.group(0)
    digits = re.sub(r"\D", "", full)
    if len(digits) == 12:
        return f"XXXX-XXXX-{digits[-4:]}"
    return full


def mask_pan_match(match: re.Match) -> str:
    """Mask a PAN pattern preserving first 2 chars and last char."""
    prefix = match.group(1)[:2]
    suffix = match.group(3)
    return f"{prefix}XXX{match.group(2)[:1]}XX{suffix}".upper()


def mask_card_match(match: re.Match) -> str:
    """Mask a 16-digit payment card number preserving the last 4 digits."""
    last4 = match.group(1)
    return f"XXXX-XXXX-XXXX-{last4}"


def mask_email_match(match: re.Match) -> str:
    """Mask an email address preserving first char and domain."""
    return f"{match.group(1)}***@{match.group(2)}"


def mask_sensitive_text(text: str) -> str:
    """Apply masking regex transformations to text if masking is enabled."""
    if not settings.ENABLE_DATA_MASKING or not text:
        return text

    # Apply masks in sequence
    masked = RE_12DIGIT.sub(mask_12digit_match, text)
    masked = RE_PAN.sub(mask_pan_match, masked)
    masked = RE_CARD.sub(mask_card_match, masked)
    masked = RE_EMAIL.sub(mask_email_match, masked)
    return masked


def mask_data(obj: Any) -> Any:
    """Recursively mask sensitive values in nested dicts, lists, or strings."""
    if not settings.ENABLE_DATA_MASKING:
        return obj

    if isinstance(obj, str):
        return mask_sensitive_text(obj)
    elif isinstance(obj, dict):
        return {k: mask_data(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [mask_data(item) for item in obj]
    elif isinstance(obj, tuple):
        return tuple(mask_data(item) for item in obj)
    return obj
