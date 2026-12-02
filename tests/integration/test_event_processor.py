
import sqlite3

from unittest.mock import patch

from backend.core.events import (
    CadenceEvent,
    EventSource,
    EventSeverity,
)
from backend.core.event_processor import EventProcessor
from backend.storage.database import initialize_database


def test_event_distribution_and_storage(tmp_path):
    db_path = tmp_path / "test_cadenceai.db"
    initialize_database(db_path)

    processor = EventProcessor()
    received_events = []

    # Redirect EventProcessor database operations to the test database.
    with (
        patch(
            "backend.core.event_processor.save_event",
            side_effect=lambda event: save_event_to_db(event, db_path),
        ),
        patch(
            "backend.core.event_processor.save_diagnosis",
            side_effect=lambda analysis, engine="python", **kwargs:
                save_diagnosis_to_db(
                    analysis, engine, db_path, **kwargs
                ),
        ),
        patch(
            "backend.core.event_processor.RuleManager"
        ) as mock_rule_manager,
        patch(
            "backend.analyzers.rule_analyzer.get_enabled_error_rules",
            return_value=[],
        ),
    ):
        mock_rule_manager.return_value = mock_rule_manager_instance = (
            mock_rule_manager.return_value
        )

        processor = EventProcessor()

        def test_handler(event):
            received_events.append(event)

        processor.register_handler(test_handler)

        event = CadenceEvent(
            source=EventSource.CIW,
            severity=EventSeverity.ERROR,
            event_type="skill_error",
            message="Undefined function encountered",
        )

        handler_count = processor.publish(event)

    assert handler_count == 3
    assert len(received_events) == 1

    with sqlite3.connect(db_path) as connection:
        saved_event = connection.execute(
            "SELECT event_id FROM events WHERE event_id = ?",
            (event.event_id,),
        ).fetchone()

        saved_diagnosis = connection.execute(
            """
            SELECT engine, detected_issue
            FROM diagnoses
            WHERE event_id = ?
            """,
            (event.event_id,),
        ).fetchone()

    assert saved_event is not None
    assert saved_diagnosis == ("python", "unknown_issue")


def save_event_to_db(event, db_path):
    from backend.storage.database import save_event
    save_event(event, db_path=db_path)


def save_diagnosis_to_db(analysis, engine, db_path, **kwargs):
    from backend.storage.database import save_diagnosis
    save_diagnosis(
        analysis,
        engine=engine,
        db_path=db_path,
        **kwargs,
    )
