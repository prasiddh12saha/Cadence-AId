
import json
import sqlite3

from unittest.mock import Mock, patch

from backend.core.events import (
    CadenceEvent,
    EventSource,
    EventSeverity,
)
from backend.core.event_processor import EventProcessor
from backend.storage.database import initialize_database
from backend.analyzers.rule_manager import RuleManager


def test_agy_rule_integration(tmp_path):
    db_path = tmp_path / "test_cadenceai.db"
    initialize_database(db_path)

    manager = RuleManager(db_path=db_path)

    suggested_rule = {
        "pattern": r"customDbOperation.*failed",
        "category": "database_error",
        "detected_issue": "Custom database operation failed",
        "probable_cause": "Database operation could not complete.",
        "recommended_investigation": "Inspect database operation arguments.",
        "validated": False,
    }

    agy_response = {
        "status": "SUCCESS",
        "response": json.dumps({
            "category": "database_error",
            "detected_issue": "Custom database operation failed",
            "probable_cause": "Invalid database operation arguments.",
            "recommended_investigation": "Inspect the operation arguments.",
            "confidence": "high",
            "missing_information": [],
            "suggested_rule": suggested_rule,
        }),
    }

    mock_bridge = Mock()
    mock_bridge.diagnose.return_value = agy_response

    event = CadenceEvent(
        source=EventSource.CIW,
        severity=EventSeverity.ERROR,
        event_type="custom_database_failure",
        message="customDbOperation failed unexpectedly",
    )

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
            "backend.core.event_processor.RuleManager",
            return_value=manager,
        ),
        patch(
            "backend.analyzers.rule_analyzer.get_enabled_error_rules",
            return_value=[],
        ),
    ):
        processor = EventProcessor(agy_bridge=mock_bridge)
        processor.publish(event)

    # Verify that AGY was called.
    mock_bridge.diagnose.assert_called_once()

    # Verify the suggested rule remains pending and disabled.
    pending_rules = manager.get_pending_rules()

    assert len(pending_rules) == 1

    rule = pending_rules[0]

    assert rule["pattern"] == suggested_rule["pattern"]
    assert rule["origin"] == "agy"
    assert rule["validation_status"] == "pending"
    assert rule["is_enabled"] == 0

    # Verify both Python and AGY diagnoses were stored.
    with sqlite3.connect(db_path) as connection:
        diagnoses = connection.execute(
            """
            SELECT engine
            FROM diagnoses
            WHERE event_id = ?
            """,
            (event.event_id,),
        ).fetchall()

    engines = {row[0] for row in diagnoses}

    assert engines == {"python", "agy"}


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
