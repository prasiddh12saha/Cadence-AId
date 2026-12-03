import subprocess
from unittest.mock import MagicMock, patch
import pytest

from backend.core.events import CadenceEvent, EventSeverity, EventSource
from backend.recovery.recovery_executor import RecoveryExecutor
from backend.recovery.recovery_manager import RecoveryManager
from backend.storage.database import initialize_database, save_event


def _setup_db_with_event(tmp_path):
    db_path = tmp_path / "test_executor.db"
    initialize_database(db_path)

    event = CadenceEvent(
        source=EventSource.SIMULATION,
        severity=EventSeverity.ERROR,
        event_type="spectre_diagnostic",
        message="ERROR (SPECTRE-16385): Convergence failure in DC analysis.",
    )
    save_event(event, db_path=db_path)
    return db_path, event


def test_execute_blocks_pending_and_rejected_repairs(tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)
    executor = RecoveryExecutor(db_path=db_path)

    pending = manager.propose_repair(event.event_id, "convergence_failure")
    with pytest.raises(PermissionError):
        executor.execute_repair(pending["repair_id"])

    rejected = manager.propose_repair(event.event_id, "drc_violation")
    manager.review_repair(rejected["repair_id"], "reject")
    with pytest.raises(PermissionError):
        executor.execute_repair(rejected["repair_id"])


def test_execute_blocks_non_allowlisted_action(tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)
    executor = RecoveryExecutor(db_path=db_path)

    proposal = manager.propose_repair(
        event.event_id,
        "unknown_issue",
        proposed_action="arbitrary_shell: rm -rf /tmp/test",
    )
    manager.review_repair(proposal["repair_id"], "approve")

    with pytest.raises(ValueError):
        executor.execute_repair(proposal["repair_id"])


@patch("backend.recovery.recovery_executor.subprocess.run")
def test_execute_dry_run_does_not_call_ssh_or_mutate_db(mock_run, tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)
    executor = RecoveryExecutor(db_path=db_path)

    proposal = manager.propose_repair(event.event_id, "convergence_failure")
    manager.review_repair(proposal["repair_id"], "approve")

    outcome = executor.execute_repair(proposal["repair_id"], dry_run=True)

    assert outcome["status"] == "dry_run"
    assert outcome["action_key"] == "relax_spectre_tolerances"
    mock_run.assert_not_called()

    stored = manager.get_repair(proposal["repair_id"])
    assert stored["action_taken"] is None
    assert stored["verification_status"] == "not_started"


@patch("backend.recovery.recovery_executor.subprocess.run")
def test_execute_approved_repair_succeeds_and_blocks_reexecution(mock_run, tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)
    executor = RecoveryExecutor(db_path=db_path)

    proposal = manager.propose_repair(event.event_id, "convergence_failure")
    manager.review_repair(proposal["repair_id"], "approve")

    mock_run.return_value = MagicMock(
        returncode=0,
        stdout="recoveryOpts options reltol=1e-2 homotopy=all",
        stderr="",
    )

    outcome = executor.execute_repair(proposal["repair_id"])

    assert outcome["status"] == "executed"
    assert outcome["action_key"] == "relax_spectre_tolerances"
    assert outcome["verification_status"] == "pending_verification"
    assert "success:" in outcome["result"]
    mock_run.assert_called_once()

    stored = manager.get_repair(proposal["repair_id"])
    assert stored["action_taken"] == "relax_spectre_tolerances"
    assert stored["verification_status"] == "pending_verification"

    with pytest.raises(RuntimeError):
        executor.execute_repair(proposal["repair_id"])


@patch("backend.recovery.recovery_executor.subprocess.run")
def test_execute_records_ssh_failure_and_timeout(mock_run, tmp_path):
    db_path, event = _setup_db_with_event(tmp_path)
    manager = RecoveryManager(db_path=db_path)
    executor = RecoveryExecutor(db_path=db_path, timeout=5)

    p_fail = manager.propose_repair(event.event_id, "lvs_mismatch")
    manager.review_repair(p_fail["repair_id"], "approve")

    mock_run.return_value = MagicMock(
        returncode=255,
        stdout="",
        stderr="ssh: connect to host cadence-rhel port 22: Connection timed out",
    )

    res_fail = executor.execute_repair(p_fail["repair_id"])
    assert res_fail["status"] == "failed"
    assert res_fail["verification_status"] == "execution_failed"
    assert "exit 255" in res_fail["result"]

    p_timeout = manager.propose_repair(event.event_id, "drc_violation")
    manager.review_repair(p_timeout["repair_id"], "approve")
    mock_run.side_effect = subprocess.TimeoutExpired(cmd="ssh", timeout=5)

    res_timeout = executor.execute_repair(p_timeout["repair_id"])
    assert res_timeout["status"] == "failed"
    assert res_timeout["verification_status"] == "execution_failed"
    assert "timed out" in res_timeout["result"]
