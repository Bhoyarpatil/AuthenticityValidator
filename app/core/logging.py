"""Structured logging with automated sensitive data masking (R6)."""
import logging
import sys

from app.core.masking import mask_sensitive_text


class MaskingFormatter(logging.Formatter):
    """Custom formatter that automatically strips sensitive data from logs."""

    def format(self, record: logging.LogRecord) -> str:
        orig = super().format(record)
        return mask_sensitive_text(orig)


def setup_logger(name: str = "authenticity_validator") -> logging.Logger:
    """Configures and returns a privacy-safe structured logger."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        handler = logging.StreamHandler(sys.stdout)
        formatter = MaskingFormatter(
            fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False
    return logger


logger = setup_logger()
