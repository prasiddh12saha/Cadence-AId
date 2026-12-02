
import sqlite3
import json

from pathlib import Path

from backend.core.events import CadenceEvent


# Project root directory
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Database file location
DB_PATH = PROJECT_ROOT / "data" / "cadenceai.db"


def initialize_database(db_path=DB_PATH):
    """Create the database and required tables."""

    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(db_path) as connection:

        connection.execute("PRAGMA foreign_keys = ON")

        connection.execute("""
            CREATE TABLE IF NOT EXISTS events (
                event_id TEXT PRIMARY KEY,
                timestamp TEXT NOT NULL,
                source TEXT NOT NULL,
                severity TEXT NOT NULL,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                raw_message TEXT,
                correlation_id TEXT,
                metadata_json TEXT
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS repair_history (
                repair_id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                diagnosis TEXT,
                proposed_action TEXT,
                action_taken TEXT,
                approval_status TEXT,
                verification_status TEXT,
                result TEXT,

                FOREIGN KEY (event_id)
                REFERENCES events(event_id)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS diagnoses (
                diagnosis_id TEXT PRIMARY KEY,
                event_id TEXT NOT NULL,
                engine TEXT NOT NULL,
                category TEXT,
                detected_issue TEXT,
                probable_cause TEXT,
                recommended_investigation TEXT,
                confidence TEXT,
                details_json TEXT,
                created_at TEXT NOT NULL,

                FOREIGN KEY (event_id)
                REFERENCES events(event_id)
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS error_rules (
                rule_id TEXT PRIMARY KEY,
                pattern TEXT NOT NULL,
                category TEXT NOT NULL,
                detected_issue TEXT NOT NULL,
                probable_cause TEXT,
                recommended_investigation TEXT,
                origin TEXT NOT NULL,
                validation_status TEXT NOT NULL,
                is_enabled INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
        """)


    print(f"Database initialized: {db_path}")


def save_event(event: CadenceEvent, db_path=DB_PATH):
    """Save a Cadence event into the database."""

    with sqlite3.connect(db_path) as connection:

        connection.execute("PRAGMA foreign_keys = ON")

        connection.execute("""
            INSERT INTO events (
                event_id, timestamp, source, severity,
                event_type, message, raw_message,
                correlation_id, metadata_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            event.event_id,
            event.timestamp.isoformat(),
            event.source,
            event.severity,
            event.event_type,
            event.message,
            event.raw_message,
            event.correlation_id,
            json.dumps(event.metadata)
        ))


def get_recent_events(limit=10, db_path=DB_PATH):
    """Retrieve the most recent events."""

    with sqlite3.connect(db_path) as connection:

        connection.row_factory = sqlite3.Row

        rows = connection.execute("""
            SELECT *
            FROM events
            ORDER BY timestamp DESC
            LIMIT ?
        """, (limit,)).fetchall()

        return [dict(row) for row in rows]

from datetime import datetime, timezone
from uuid import uuid4


def seed_error_rules(rules, db_path=DB_PATH):
    """Insert predefined rules into SQLite without creating duplicates."""

    with sqlite3.connect(db_path) as connection:
        for rule in rules:

            # Avoid inserting a rule that already exists.
            existing = connection.execute(
                "SELECT 1 FROM error_rules WHERE pattern = ?",
                (rule["pattern"],)
            ).fetchone()

            if existing:
                continue

            connection.execute("""
                INSERT INTO error_rules (
                    rule_id,
                    pattern,
                    category,
                    detected_issue,
                    probable_cause,
                    recommended_investigation,
                    origin,
                    validation_status,
                    is_enabled,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                str(uuid4()),
                rule["pattern"],
                rule["category"],
                rule["issue"],
                rule["cause"],
                rule["investigation"],
                "manual",
                "validated",
                1,
                datetime.now(timezone.utc).isoformat()
            ))

    print("Predefined error rules seeded successfully.")

def get_enabled_error_rules(db_path=DB_PATH):
    """Retrieve only validated and enabled error rules."""

    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row

        rows = connection.execute("""
            SELECT *
            FROM error_rules
            WHERE validation_status = 'validated'
              AND is_enabled = 1
            ORDER BY created_at
        """).fetchall()

        return [dict(row) for row in rows]


def save_diagnosis(
    analysis,
    engine="python",
    details=None,
    db_path=DB_PATH,
    event_id=None
):
    """Save a Python or AGY diagnosis into SQLite."""

    diagnosis_event_id = event_id or analysis.event_id

    # Preserve additional AGY information.
    if details is None:
        details = {}

    with sqlite3.connect(db_path) as connection:
        connection.execute("PRAGMA foreign_keys = ON")

        connection.execute("""
            INSERT INTO diagnoses (
                diagnosis_id, event_id, engine, category, detected_issue,
                probable_cause, recommended_investigation, confidence,
                details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(uuid4()),
            diagnosis_event_id,
            engine,
            analysis.category,
            analysis.detected_issue,
            analysis.probable_cause,
            analysis.recommended_investigation,
            analysis.confidence,
            json.dumps(details),
            datetime.now(timezone.utc).isoformat()
        ))

    print(f"Diagnosis saved: {analysis.detected_issue}")
