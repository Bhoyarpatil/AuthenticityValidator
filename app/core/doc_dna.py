"""Document DNA: Perceptual hashing and structural fingerprinting (C5)."""
import hashlib
import re
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.config import settings
from app.core.logging import logger
from app.models.page import DocumentBundle


def compute_text_skeleton_hash(text: str) -> str:
    """Compute a structure-only fingerprint of document text (word length patterns)."""
    words = re.findall(r"\b\w+\b", text)
    skeleton = ",".join(str(len(w)) for w in words[:150])
    return hashlib.sha256(skeleton.encode("utf-8")).hexdigest()


def compute_perceptual_hash(bundle: DocumentBundle) -> str | None:
    """Compute perceptual image hash of the first page."""
    if not bundle.pages or bundle.pages[0].image is None:
        return None
    try:
        import imagehash
        phash = imagehash.phash(bundle.pages[0].image)
        return str(phash)
    except ImportError:
        img = bundle.pages[0].image.convert("L").resize((8, 8))
        pixels = list(img.getdata())
        avg = sum(pixels) / len(pixels)
        bits = "".join("1" if p > avg else "0" for p in pixels)
        return f"{int(bits, 2):016x}"
    except Exception as exc:
        logger.debug(f"Perceptual hash failed: {exc}")
        return None


def hamming_distance(h1: str, h2: str) -> int:
    """Compute Hamming distance between two hex string hashes."""
    try:
        val1 = int(h1, 16)
        val2 = int(h2, 16)
        return bin(val1 ^ val2).count("1")
    except Exception:
        return 999


class DocumentDnaRegistry:
    """Local SQLite registry storing hashes only to detect altered near-duplicates (C5)."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (settings.BASE_DIR / settings.DOCUMENT_DNA_DB_PATH)
        self._init_db()

    @contextmanager
    def _get_connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.db_path)
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS document_dna (
                    doc_sha256 TEXT PRIMARY KEY,
                    perceptual_hash TEXT,
                    text_fingerprint TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.commit()

    def inspect_and_record(self, bundle: DocumentBundle) -> dict[str, Any]:
        """Check Document DNA for near-duplicate alterations and optionally record hashes."""
        if not settings.ENABLE_DOCUMENT_DNA:
            return {"enabled": False}

        phash = compute_perceptual_hash(bundle)
        text_fp = compute_text_skeleton_hash(bundle.full_text)
        doc_sha256 = bundle.sha256
        has_text = len(bundle.full_text.strip()) >= 30  # empty-text docs all share one skeleton: never a "match"

        near_duplicates = []

        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM document_dna WHERE doc_sha256 != ?", (doc_sha256,)
            ).fetchall()

            for row in rows:
                p_match = False
                t_match = False

                if phash and row["perceptual_hash"]:
                    dist = hamming_distance(phash, row["perceptual_hash"])
                    if dist <= 10:
                        p_match = True

                if text_fp == row["text_fingerprint"] and has_text:
                    t_match = True

                if p_match or t_match:
                    near_duplicates.append({
                        "prior_sha256": row["doc_sha256"],
                        "created_at": row["created_at"],
                        "visual_match": p_match,
                        "text_match": t_match,
                    })

            conn.execute(
                """
                INSERT OR REPLACE INTO document_dna (doc_sha256, perceptual_hash, text_fingerprint)
                VALUES (?, ?, ?)
                """,
                (doc_sha256, phash or "", text_fp),
            )
            conn.commit()

        return {
            "enabled": True,
            "has_near_duplicate": len(near_duplicates) > 0,
            "matches": near_duplicates,
        }

    def delete_entry(self, doc_sha256: str) -> bool:
        """Delete a Document DNA record by SHA-256 hash."""
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM document_dna WHERE doc_sha256 = ?", (doc_sha256,))
            conn.commit()
            return cursor.rowcount > 0

    def purge_all(self) -> None:
        """Purge all stored Document DNA records."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM document_dna")
            conn.commit()


dna_registry = DocumentDnaRegistry()
