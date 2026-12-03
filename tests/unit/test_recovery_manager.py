import sqlite3
import pytest

from backend.core.events import CadenceEvent, EventSeverity, EventSource
from backend.recovery.recovery_manager import RecoveryManager
from backend.storage.database import initialize_database, save_event


def _setup_db_with_event(tmp_path):
    db_path = tmp_path / "test_recovery.db"
    initialize_database(db_path)

    event = CadenceEvent(
        source=EventSource.DRC,
        severity=EventSeverity.ERROR,
        event_type="drc_violation",
        message="OXIDER.W.1.1: Oxide resistor width must be >= 0.2 um",
    )
    save_event(event, db_path=db_path)
    return db_path, event


def test_propose_repair_uses_template_and_starts_pending(tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)

    proposal = manager.propose_repair(event.event_id, "drc_violation")

    assert proposal["approval_status"] == "pending"
    assert proposal["verification_status"] == "not_started"
    assert "highlight_drc_markers" in proposal["proposed_action"]

    pending = manager.get_pending_repairs()
    assert len(pending) == 1
    assert pending[0]["repair_id"] == proposal["repair_id"]


def test_propose_repair_default_and_custom_action(tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)

    fallback = manager.propose_repair(event.event_id, "unknown_issue")
    assert fallback["proposed_action"] == RecoveryManager.DEFAULT_ACTION

    custom = manager.propose_repair(
        event.event_id,
        "lvs_mismatch",
        proposed_action="Switch LVS rule deck to gpdk045.",
    )
    assert custom["proposed_action"] == "Switch LVS rule deck to gpdk045."


def test_review_repair_approve_and_reject(tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)

    p1 = manager.propose_repair(event.event_id, "drc_violation")
    p2 = manager.propose_repair(event.event_id, "lvs_mismatch")

    res1 = manager.review_repair(p1["repair_id"], "approve")
    res2 = manager.review_repair(p2["repair_id"], "reject")

    assert res1["approval_status"] == "approved"
    assert res2["approval_status"] == "rejected"
    assert manager.get_pending_repairs() == []

    stored = manager.get_repair(p1["repair_id"])
    assert stored["approval_status"] == "approved"
    assert stored["action_taken"] is None


def test_review_repair_blocks_invalid_or_duplicate_review(tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)

    proposal = manager.propose_repair(event.event_id, "convergence_failure")

    with pytest.raises(ValueError):
        manager.review_repair(proposal["repair_id"], "auto_run")

    manager.review_repair(proposal["repair_id"], "approve")

    with pytest.raises(ValueError):
        manager.review_repair(proposal["repair_id"], "reject")


def test_propose_repair_enforces_event_foreign_key(tmp_path):
    db_path = tmp_path / "test_fk.db"
    initialize_database(db_path)
    manager = RecoveryManager(db_path=db_path)

    with pytest.raises(sqlite3.IntegrityError):
        manager.propose_repair("non-existent-event-id", "drc_violation")
