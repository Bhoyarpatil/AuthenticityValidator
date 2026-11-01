"""Template Registry storing layout and field-position signatures (C6)."""
import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

from app.config import settings
from app.core.logging import logger


class TemplateRegistry:
    """Manages registered genuine layout templates (stores signatures, never raw files) (C6)."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (settings.BASE_DIR / "template_registry.sqlite3")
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
                CREATE TABLE IF NOT EXISTS templates (
                    template_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    fixed_anchors TEXT NOT NULL,
                    field_keys TEXT NOT NULL,
                    page_count INTEGER NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            conn.commit()

    def register_template(
        self,
        template_id: str,
        name: str,
        category: str,
        text_content: str,
        page_count: int,
    ) -> dict[str, Any]:
        """Register a layout template by extracting fixed anchors and structure."""
        lines = [line.strip() for line in text_content.splitlines() if len(line.strip()) > 3]
        anchors = lines[:5] + lines[-3:] if len(lines) >= 8 else lines

        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO templates (template_id, name, category, fixed_anchors, field_keys, page_count)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    template_id,
                    name,
                    category,
                    json.dumps(anchors),
                    json.dumps(["name", "date", "id_number", "institution"]),
                    page_count,
                ),
            )
            conn.commit()

        logger.info(f"Registered template '{name}' ({template_id})")
        return {"template_id": template_id, "name": name, "anchors_count": len(anchors)}

    def match_template(self, text_content: str, page_count: int) -> dict[str, Any] | None:
        """Find the closest matching template based on structural anchors."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM templates").fetchall()

        best_match = None
        best_score = 0.0

        for row in rows:
            anchors = json.loads(row["fixed_anchors"])
            if not anchors:
                continue

            matched_anchors = 0
            for anchor in anchors:
                if fuzz.partial_ratio(anchor.lower(), text_content.lower()) > 85:
                    matched_anchors += 1

            score = (matched_anchors / len(anchors)) * 100.0
            if score > best_score and score >= 65.0:
                best_score = score
                best_match = {
                    "template_id": row["template_id"],
                    "name": row["name"],
                    "category": row["category"],
                    "match_score": score,
                    "anchors_matched": matched_anchors,
                    "total_anchors": len(anchors),
                }

        return best_match

    def list_templates(self) -> list[dict[str, Any]]:
        """List all registered template summaries."""
        with self._get_connection() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT template_id, name, category, page_count, created_at FROM templates"
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_template(self, template_id: str) -> bool:
        """Delete a registered template."""
        with self._get_connection() as conn:
            cursor = conn.execute("DELETE FROM templates WHERE template_id = ?", (template_id,))
            conn.commit()
            return cursor.rowcount > 0


template_registry = TemplateRegistry()
