
import sqlite3

from backend.core.events import (
    CadenceEvent,
    EventSource,
    EventSeverity,
)
from backend.analyzers.rule_analyzer import RuleBasedAnalyzer
from backend.storage.database import (
    initialize_database,
    save_event,
    save_diagnosis,
)


def test_python_diagnosis_persistence(tmp_path, monkeypatch):
    db_path = tmp_path / "test_cadenceai.db"
    initialize_database(db_path)

    # Create a test event.
    event = CadenceEvent(
        source=EventSource.CIW,
        severity=EventSeverity.ERROR,
        event_type="skill_error",
        message="Undefined function encountered",
    )

    save_event(event, db_path=db_path)

    # Ensure the analyzer does not read production rules.
    monkeypatch.setattr(
        "backend.analyzers.rule_analyzer.get_enabled_error_rules",
        lambda: [],
    )

    analyzer = RuleBasedAnalyzer()
    result = analyzer.analyze(event)

    save_diagnosis(
        result,
        engine="python",
        db_path=db_path,
    )

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            """
            SELECT event_id, engine, detected_issue, confidence
            FROM diagnoses
            WHERE event_id = ?
            """,
            (event.event_id,),
        ).fetchone()

    assert row is not None
    assert row[0] == event.event_id
    assert row[1] == "python"
    assert row[2] == "unknown_issue"
