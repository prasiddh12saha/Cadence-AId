from unittest.mock import MagicMock, patch
import pytest

import backend.analyzers.rule_analyzer as rule_analyzer_module
import backend.core.event_processor as event_processor_module
from backend.core.event_processor import EventProcessor
from backend.core.events import CadenceEvent, EventSeverity, EventSource
from backend.recovery.recovery_executor import RecoveryExecutor
from backend.recovery.recovery_manager import RecoveryManager
from backend.storage import database as db


def _init_isolated_env(tmp_path, monkeypatch):
    db_path = tmp_path / "recovery_integration.db"
    db.initialize_database(db_path)
    db.seed_error_rules(
        [
            {
                "pattern": r"drc_violation|OXIDER\.W",
                "category": "layout_drc",
                "issue": "drc_violation",
                "cause": "Layout geometry violates foundry DRC rules.",
                "investigation": "Inspect Diva DRC markers in layout.",
            }
        ],
        db_path=db_path,
    )

    def _save_event(event):
        db.save_event(event, db_path=db_path)

    def _save_diagnosis(analysis, engine="python", details=None, event_id=None):
        db.save_diagnosis(
            analysis,
            engine=engine,
            details=details,
            db_path=db_path,
            event_id=event_id,
        )

    def _get_enabled_rules():
        return db.get_enabled_error_rules(db_path=db_path)

    monkeypatch.setattr(event_processor_module, "save_event", _save_event)
    monkeypatch.setattr(event_processor_module, "save_diagnosis", _save_diagnosis)
    monkeypatch.setattr(
        rule_analyzer_module, "get_enabled_error_rules", _get_enabled_rules
    )

    recovery_manager = RecoveryManager(db_path=db_path)
    recovery_executor = RecoveryExecutor(db_path=db_path)
    processor = EventProcessor(recovery_manager=recovery_manager)

    return db_path, processor, recovery_manager, recovery_executor


@patch("backend.recovery.recovery_executor.subprocess.run")
def test_end_to_end_recovery_proposal_approval_and_execution(
    mock_run, tmp_path, monkeypatch
):
    _, processor, manager, executor = _init_isolated_env(tmp_path, monkeypatch)

    # 1. INFO event should NOT trigger a recovery proposal.
    info_event = CadenceEvent(
        source=EventSource.DRC,
        severity=EventSeverity.INFO,
        event_type="drc_clean",
        message="Total errors found: 0",
    )
    processor.publish(info_event)
    assert manager.get_pending_repairs() == []

    # 2. ERROR event triggers Python diagnosis + pending recovery proposal.
    error_event = CadenceEvent(
        source=EventSource.DRC,
        severity=EventSeverity.ERROR,
        event_type="drc_violation",
        message="OXIDER.W.1.1: Oxide resistor width must be >= 0.2 um",
    )
    processor.publish(error_event)

    pending = manager.get_pending_repairs()
    assert len(pending) == 1
    repair_id = pending[0]["repair_id"]
    assert pending[0]["event_id"] == error_event.event_id
    assert pending[0]["diagnosis"] == "drc_violation"
    assert pending[0]["approval_status"] == "pending"
    assert pending[0]["action_taken"] is None

    # 3. Unapproved execution must be blocked.
    with pytest.raises(PermissionError):
        executor.execute_repair(repair_id)
    mock_run.assert_not_called()

    # 4. Manual approval unlocks allowlisted execution.
    review = manager.review_repair(repair_id, "approve")
    assert review["approval_status"] == "approved"

    mock_run.return_value = MagicMock(
        returncode=0,
        stdout="OXIDER.W.1.1: Oxide resistor width must be >= 0.2 um",
        stderr="",
    )
    outcome = executor.execute_repair(repair_id)

    assert outcome["status"] == "executed"
    assert outcome["action_key"] == "highlight_drc_markers"
    assert outcome["verification_status"] == "pending_verification"
    mock_run.assert_called_once()

    stored = manager.get_repair(repair_id)
    assert stored["action_taken"] == "highlight_drc_markers"
    assert stored["verification_status"] == "pending_verification"
    assert stored["result"].startswith("success:")
