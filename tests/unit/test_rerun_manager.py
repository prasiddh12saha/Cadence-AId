import subprocess
from unittest.mock import MagicMock, patch
import pytest

from backend.core.events import CadenceEvent, EventSeverity, EventSource
from backend.recovery.recovery_executor import RecoveryExecutor
from backend.recovery.recovery_manager import RecoveryManager
from backend.recovery.rerun_manager import RerunManager
from backend.storage.database import initialize_database, save_event


def _setup_executed_repair(
    tmp_path,
    source: EventSource,
    event_type: str,
    message: str,
    diagnosis: str,
):
    db_path = tmp_path / f"test_rerun_{source.value}.db"
    initialize_database(db_path)

    event = CadenceEvent(
        source=source,
        severity=EventSeverity.ERROR,
        event_type=event_type,
        message=message,
    )
    save_event(event, db_path=db_path)

    manager = RecoveryManager(db_path=db_path)
    executor = RecoveryExecutor(db_path=db_path)

    proposal = manager.propose_repair(event.event_id, diagnosis)
    manager.review_repair(proposal["repair_id"], "approve")

    with patch("backend.recovery.recovery_executor.subprocess.run") as mock_exec:
        mock_exec.return_value = MagicMock(returncode=0, stdout="ok", stderr="")
        executor.execute_repair(proposal["repair_id"])

    return db_path, manager, proposal["repair_id"]


def test_rerun_blocks_unapproved_and_unexecuted_repairs(tmp_path):
    db_path = tmp_path / "test_guards.db"
    initialize_database(db_path)

    event = CadenceEvent(
        source=EventSource.LVS,
        severity=EventSeverity.ERROR,
        event_type="lvs_mismatch",
        message="The net-lists failed to match.",
    )
    save_event(event, db_path=db_path)

    manager = RecoveryManager(db_path=db_path)
    rerun = RerunManager(db_path=db_path)

    with pytest.raises(ValueError):
        rerun.rerun_and_verify("missing-repair-id")

    pending = manager.propose_repair(event.event_id, "lvs_mismatch")
    with pytest.raises(PermissionError):
        rerun.rerun_and_verify(pending["repair_id"])

    manager.review_repair(pending["repair_id"], "approve")
    with pytest.raises(RuntimeError):
        rerun.rerun_and_verify(pending["repair_id"])


@patch("backend.recovery.rerun_manager.subprocess.run")
def test_rerun_dry_run_does_not_call_ssh_or_mutate_db(mock_run, tmp_path):
    db_path, manager, repair_id = _setup_executed_repair(
        tmp_path,
        source=EventSource.DRC,
        event_type="drc_violation",
        message="OXIDER.W.1.1: Oxide resistor width must be >= 0.2 um",
        diagnosis="drc_violation",
    )
    rerun = RerunManager(db_path=db_path)

    outcome = rerun.rerun_and_verify(repair_id, dry_run=True)

    assert outcome["status"] == "dry_run"
    assert outcome["source"] == "drc"
    assert outcome["attempt"] == 1
    mock_run.assert_not_called()

    stored = manager.get_repair(repair_id)
    assert stored["verification_status"] == "pending_verification"


@patch("backend.recovery.rerun_manager.subprocess.run")
def test_rerun_lvs_verifies_clean_and_blocks_reverify(mock_run, tmp_path):
    db_path, manager, repair_id = _setup_executed_repair(
        tmp_path,
        source=EventSource.LVS,
        event_type="lvs_mismatch",
        message="The net-lists failed to match.",
        diagnosis="lvs_mismatch",
    )
    rerun = RerunManager(db_path=db_path)

    mock_run.return_value = MagicMock(
        returncode=0,
        stdout="@(#)$CDS: LVS\nThe net-lists match.\n",
        stderr="",
    )

    outcome = rerun.rerun_and_verify(repair_id)

    assert outcome["verification_status"] == "verified"
    assert outcome["attempt"] == 1
    assert "[rerun 1/2] verified:" in outcome["result"]

    stored = manager.get_repair(repair_id)
    assert stored["verification_status"] == "verified"

    with pytest.raises(RuntimeError):
        rerun.rerun_and_verify(repair_id)


@patch("backend.recovery.rerun_manager.subprocess.run")
def test_rerun_drc_uses_latest_summary_line(mock_run, tmp_path):
    db_path, _, repair_id = _setup_executed_repair(
        tmp_path,
        source=EventSource.DRC,
        event_type="drc_violation",
        message="OXIDER.W.1.1: width violation",
        diagnosis="drc_violation",
    )
    rerun = RerunManager(db_path=db_path)

    # Earlier errors followed by a clean rerun summary -> verified.
    mock_run.return_value = MagicMock(
        returncode=0,
        stdout=(
            "\\o OXIDER.W.1.1: width violation\n"
            "\\o Total errors found: 1\n"
            "\\o Total errors found: 0\n"
        ),
        stderr="",
    )

    outcome = rerun.rerun_and_verify(repair_id)
    assert outcome["verification_status"] == "verified"


@patch("backend.recovery.rerun_manager.subprocess.run")
def test_rerun_simulation_retry_cap_and_manual_escalation(mock_run, tmp_path):
    db_path, manager, repair_id = _setup_executed_repair(
        tmp_path,
        source=EventSource.SIMULATION,
        event_type="spectre_diagnostic",
        message="ERROR (SPECTRE-16385): Convergence failure.",
        diagnosis="convergence_failure",
    )
    rerun = RerunManager(db_path=db_path, max_retries=2)

    mock_run.return_value = MagicMock(
        returncode=0,
        stdout="ERROR (SPECTRE-16385): Still failing DC convergence.\n",
        stderr="",
    )

    first = rerun.rerun_and_verify(repair_id)
    assert first["attempt"] == 1
    assert first["verification_status"] == "failed"
    assert "[rerun 1/2] failed:" in first["result"]

    second = rerun.rerun_and_verify(repair_id)
    assert second["attempt"] == 2
    assert second["verification_status"] == "escalated_manual"
    assert "[rerun 2/2] escalated_manual:" in second["result"]

    stored = manager.get_repair(repair_id)
    assert stored["verification_status"] == "escalated_manual"

    with pytest.raises(RuntimeError):
        rerun.rerun_and_verify(repair_id)


@patch("backend.recovery.rerun_manager.subprocess.run")
def test_rerun_handles_timeout_and_ssh_error(mock_run, tmp_path):
    db_path, _, repair_id = _setup_executed_repair(
        tmp_path,
        source=EventSource.SIMULATION,
        event_type="spectre_diagnostic",
        message="ERROR (SPECTRE-16385): Convergence failure.",
        diagnosis="convergence_failure",
    )
    rerun = RerunManager(db_path=db_path, timeout=5, max_retries=2)

    mock_run.side_effect = subprocess.TimeoutExpired(cmd="ssh", timeout=5)
    res1 = rerun.rerun_and_verify(repair_id)
    assert res1["verification_status"] == "failed"
    assert "timed out" in res1["result"]

    mock_run.side_effect = None
    mock_run.return_value = MagicMock(
        returncode=255,
        stdout="",
        stderr="Connection refused",
    )
    res2 = rerun.rerun_and_verify(repair_id)
    assert res2["verification_status"] == "escalated_manual"
    assert "exit" in res2["result"] or "exited with code 255" in res2["result"]
