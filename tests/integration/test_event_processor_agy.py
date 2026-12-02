
import sqlite3

from unittest.mock import Mock, patch

from backend.core.events import (
    CadenceEvent,
    EventSource,
    EventSeverity,
)
from backend.core.event_processor import EventProcessor
from backend.storage.database import initialize_database


def test_selective_agy_escalation(tmp_path):
    db_path = tmp_path / "test_cadenceai.db"
    initialize_database(db_path)

    mock_response = {
        "status": "SUCCESS",
        "response": """
        {
            "category": "skill_error",
            "detected_issue": "Unknown database operation failure",
            "probable_cause": "Invalid database operation or arguments.",
            "recommended_investigation": "Inspect the SKILL function arguments.",
            "confidence": "high",
            "missing_information": [],
            "suggested_rule": null
        }
        """,
    }

    mock_agy = Mock()
    mock_agy.diagnose.return_value = mock_response

    # Provide one known rule to the analyzer.
    known_rule = {
        "pattern": r"undefined function",
        "category": "skill_error",
        "detected_issue": "undefined_function",
        "probable_cause": "Function is not defined.",
        "recommended_investigation": "Check function definition.",
    }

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
            "backend.analyzers.rule_analyzer.get_enabled_error_rules",
            return_value=[known_rule],
        ),
    ):
        processor = EventProcessor(agy_bridge=mock_agy)

        # TEST 1: Known error must not trigger AGY.
        known_event = CadenceEvent(
            source=EventSource.CIW,
            severity=EventSeverity.ERROR,
            event_type="skill_error",
            message="undefined function testFunction",
        )

        processor.publish(known_event)
        mock_agy.diagnose.assert_not_called()

        # TEST 2: Unknown error must trigger AGY.
        unknown_event = CadenceEvent(
            source=EventSource.CIW,
            severity=EventSeverity.ERROR,
            event_type="database_error",
            message="Unrecognized database operation XYZ_987654",
        )

        processor.publish(unknown_event)
        mock_agy.diagnose.assert_called_once()

        # TEST 3: Unknown warning must not trigger another AGY call.
        warning_event = CadenceEvent(
            source=EventSource.CIW,
            severity=EventSeverity.WARNING,
            event_type="unknown_warning",
            message="Unrecognized warning XYZ_123456",
        )

        processor.publish(warning_event)
        mock_agy.diagnose.assert_called_once()

    # TEST 4: Verify database records.
    with sqlite3.connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT event_id, engine
            FROM diagnoses
            WHERE event_id IN (?, ?, ?)
            """,
            (
                known_event.event_id,
                unknown_event.event_id,
                warning_event.event_id,
            ),
        ).fetchall()

    stored = {(event_id, engine) for event_id, engine in rows}

    assert (known_event.event_id, "python") in stored
    assert (known_event.event_id, "agy") not in stored

    assert (unknown_event.event_id, "python") in stored
    assert (unknown_event.event_id, "agy") in stored

    assert (warning_event.event_id, "python") in stored
    assert (warning_event.event_id, "agy") not in stored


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
