from unittest.mock import MagicMock, patch
import pytest

import backend.analyzers.rule_analyzer as rule_analyzer_module
import backend.core.event_processor as event_processor_module
from backend.core.event_processor import EventProcessor
from backend.core.events import CadenceEvent, EventSeverity, EventSource
from backend.recovery.recovery_executor import RecoveryExecutor
from backend.recovery.recovery_manager import RecoveryManager
from backend.recovery.rerun_manager import RerunManager
from backend.storage import database as db


def _init_loop_env(tmp_path, monkeypatch):
    db_path = tmp_path / "self_healing_loop.db"
    db.initialize_database(db_path)
    db.seed_error_rules(
        [
            {
                "pattern": r"net-lists failed to match|lvs_mismatch",
                "category": "layout_lvs",
                "issue": "lvs_mismatch",
                "cause": "Layout and schematic netlists do not match.",
                "investigation": "Inspect Diva LVS probe files.",
            },
            {
                "pattern": r"convergence failure|SPECTRE-16385",
                "category": "simulation",
                "issue": "convergence_failure",
                "cause": "Spectre failed to reach DC convergence.",
                "investigation": "Relax reltol or enable homotopy.",
            },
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

    manager = RecoveryManager(db_path=db_path)
    executor = RecoveryExecutor(db_path=db_path)
    rerun = RerunManager(db_path=db_path, max_retries=2)
    processor = EventProcessor(recovery_manager=manager)

    return processor, manager, executor, rerun


@patch("subprocess.run")
def test_self_healing_loop_verifies_after_approved_repair(
    mock_run, tmp_path, monkeypatch
):
    processor, manager, executor, rerun = _init_loop_env(tmp_path, monkeypatch)

    event = CadenceEvent(
        source=EventSource.LVS,
        severity=EventSeverity.ERROR,
        event_type="lvs_mismatch",
        message="LVS failed: The net-lists failed to match.",
    )
    processor.publish(event)

    pending = manager.get_pending_repairs()
    assert len(pending) == 1
    repair_id = pending[0]["repair_id"]

    manager.review_repair(repair_id, "approve")

    mock_run.side_effect = [
        MagicMock(
            returncode=0,
            stdout="devbad.out: Device does not cross-match.",
            stderr="",
        ),
        MagicMock(
            returncode=0,
            stdout="@(#)$CDS: LVS\nThe net-lists match.\n",
            stderr="",
        ),
    ]

    exec_result = executor.execute_repair(repair_id)
    assert exec_result["status"] == "executed"
    assert exec_result["action_key"] == "inspect_lvs_probes"

    verify_result = rerun.rerun_and_verify(repair_id)
    assert verify_result["verification_status"] == "verified"
    assert verify_result["attempt"] == 1

    stored = manager.get_repair(repair_id)
    assert stored["approval_status"] == "approved"
    assert stored["action_taken"] == "inspect_lvs_probes"
    assert stored["verification_status"] == "verified"
    assert "[rerun 1/2] verified:" in stored["result"]


@patch("subprocess.run")
def test_self_healing_loop_escalates_after_max_retries(
    mock_run, tmp_path, monkeypatch
):
    processor, manager, executor, rerun = _init_loop_env(tmp_path, monkeypatch)

    event = CadenceEvent(
        source=EventSource.SIMULATION,
        severity=EventSeverity.ERROR,
        event_type="spectre_diagnostic",
        message="ERROR (SPECTRE-16385): Convergence failure in DC analysis.",
    )
    processor.publish(event)

    repair_id = manager.get_pending_repairs()[0]["repair_id"]
    manager.review_repair(repair_id, "approve")

    mock_run.side_effect = [
        MagicMock(
            returncode=0,
            stdout="recoveryOpts options reltol=1e-2 homotopy=all",
            stderr="",
        ),
        MagicMock(
            returncode=0,
            stdout="ERROR (SPECTRE-16385): Convergence failure persists.\n",
            stderr="",
        ),
        MagicMock(
            returncode=0,
            stdout="ERROR (SPECTRE-16385): Convergence failure persists.\n",
            stderr="",
        ),
    ]

    exec_result = executor.execute_repair(repair_id)
    assert exec_result["status"] == "executed"

    attempt_1 = rerun.rerun_and_verify(repair_id)
    assert attempt_1["verification_status"] == "failed"
    assert attempt_1["attempt"] == 1

    attempt_2 = rerun.rerun_and_verify(repair_id)
    assert attempt_2["verification_status"] == "escalated_manual"
    assert attempt_2["attempt"] == 2

    with pytest.raises(RuntimeError):
        rerun.rerun_and_verify(repair_id)
