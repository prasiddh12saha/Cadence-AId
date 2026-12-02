
import re
import sqlite3
from uuid import uuid4
from datetime import datetime, timezone

from backend.storage.database import DB_PATH


class RuleManager:
    """Manages AI-generated error rules and their validation lifecycle."""

    REQUIRED_FIELDS = (
        "pattern",
        "category",
        "detected_issue",
        "probable_cause",
        "recommended_investigation",
    )

    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path

    def add_suggested_rule(self, suggestion):
        """Store an AI-generated rule as pending and disabled."""

        if not isinstance(suggestion, dict):
            raise ValueError("Rule suggestion must be a dictionary.")

        missing = [
            field for field in self.REQUIRED_FIELDS
            if not isinstance(suggestion.get(field), str)
            or not suggestion[field].strip()
        ]

        if missing:
            raise ValueError(
                f"Rule suggestion is missing valid fields: {missing}"
            )

        pattern = suggestion["pattern"].strip()

        # Reject invalid regular expressions before storing them.
        try:
            re.compile(pattern)
        except re.error as error:
            raise ValueError("Suggested rule contains an invalid regex.") from error

        with sqlite3.connect(self.db_path) as connection:

            existing = connection.execute(
                "SELECT rule_id FROM error_rules WHERE pattern = ?",
                (pattern,)
            ).fetchone()

            if existing:
                return {
                    "status": "duplicate",
                    "rule_id": existing[0]
                }

            rule_id = str(uuid4())

            connection.execute("""
                INSERT INTO error_rules (
                    rule_id, pattern, category, detected_issue,
                    probable_cause, recommended_investigation,
                    origin, validation_status, is_enabled, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                rule_id,
                pattern,
                suggestion["category"],
                suggestion["detected_issue"],
                suggestion["probable_cause"],
                suggestion["recommended_investigation"],
                "agy",
                "pending",
                0,
                datetime.now(timezone.utc).isoformat()
            ))

        return {
            "status": "pending",
            "rule_id": rule_id
        }

    def get_pending_rules(self):
        """Retrieve AI-generated rules awaiting manual review."""

        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row

            rows = connection.execute("""
                SELECT *
                FROM error_rules
                WHERE validation_status = 'pending'
                  AND is_enabled = 0
                ORDER BY created_at
            """).fetchall()

            return [dict(row) for row in rows]

    def review_rule(self, rule_id, decision):
        """Validate or reject a pending rule."""

        if decision not in ("validate", "reject"):
            raise ValueError(
                "Decision must be 'validate' or 'reject'."
            )

        if decision == "validate":
            status = "validated"
            enabled = 1
        else:
            status = "rejected"
            enabled = 0

        with sqlite3.connect(self.db_path) as connection:

            cursor = connection.execute("""
                UPDATE error_rules
                SET validation_status = ?,
                    is_enabled = ?
                WHERE rule_id = ?
                  AND validation_status = 'pending'
                  AND is_enabled = 0
                  AND origin = 'agy'
            """, (status, enabled, rule_id))

            if cursor.rowcount == 0:
                raise ValueError(
                    "Rule not found or is not awaiting review."
                )

        return {
            "rule_id": rule_id,
            "validation_status": status,
            "is_enabled": bool(enabled)
        }
