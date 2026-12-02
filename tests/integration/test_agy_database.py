
import json
import sqlite3

from backend.core.events import (
    CadenceEvent,
    EventSource,
    EventSeverity,
)
from backend.storage.database import (
    initialize_database,
    save_event,
    save_diagnosis,
)
from backend.diagnostics.response_parser import parse_agy_response


def test_agy_diagnosis_storage_and_event_linking(tmp_path):
    # Create an isolated temporary database.
    db_path = tmp_path / "test_cadenceai.db"
    initialize_database(db_path)

    # Create and store a simulated Cadence event.
    event = CadenceEvent(
        source=EventSource.CIW,
        severity=EventSeverity.ERROR,
        event_type="skill_error",
        message="Invalid cellView",
        raw_message="dbOpenCellViewByType: invalid cellView",
    )

    save_event(event, db_path=db_path)

    # Simulate a parsed AGY response.
    mock_response = """
    {
        "category": "skill_error",
        "detected_issue": "Invalid cellView",
        "probable_cause": "The requested cellView may not exist.",
        "recommended_investigation": "Verify library, cell and view names.",
        "confidence": "high",
        "missing_information": ["Library path"],
        "suggested_rule": {
            "description": "Invalid cellView error",
            "validated": true
        }
    }
    """

    diagnosis = parse_agy_response(mock_response)

    # Store diagnosis against the original event.
    save_diagnosis(
        diagnosis,
        engine="agy",
        event_id=event.event_id,
        details={
            "missing_information": diagnosis.missing_information,
            "suggested_rule": diagnosis.suggested_rule,
        },
        db_path=db_path,
    )

    # Verify database contents.
    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row

        row = connection.execute(
            """
            SELECT *
            FROM diagnoses
            WHERE event_id = ? AND engine = 'agy'
            """,
            (event.event_id,),
        ).fetchone()

    assert row is not None
    assert row["event_id"] == event.event_id
    assert row["engine"] == "agy"
    assert row["detected_issue"] == "Invalid cellView"

    details = json.loads(row["details_json"])

    assert details["suggested_rule"]["validated"] is False
    assert details["missing_information"] == ["Library path"]
