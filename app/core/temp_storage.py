"""Ephemeral temporary storage management with guaranteed deletion (R6)."""
import os
import shutil
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from app.core.logging import logger


@contextmanager
def ephemeral_temp_dir(prefix: str = "av_req_") -> Generator[Path, None, None]:
    """Context manager creating a temporary directory guaranteed to be purged on exit.

    Ensures that uploaded documents never persist beyond the active request lifecycle.
    """
    temp_path = Path(tempfile.mkdtemp(prefix=prefix))
    try:
        logger.debug(f"Created ephemeral workspace at {temp_path}")
        yield temp_path
    finally:
        try:
            if temp_path.exists():
                shutil.rmtree(temp_path, ignore_errors=True)
                logger.debug(f"Purged ephemeral workspace at {temp_path}")
        except Exception as exc:
            logger.error(f"Error purging ephemeral workspace {temp_path}: {exc}")


def sanitize_filename(filename: str) -> str:
    """Sanitize filename to prevent directory traversal attacks."""
    clean_name = os.path.basename(filename).strip()
    # Remove any dangerous characters
    clean_name = "".join(c for c in clean_name if c.isalnum() or c in "._- ")
    return clean_name or "document"
