import logging
import sqlite3
import subprocess

from backend.recovery.recovery_manager import RecoveryManager
from backend.storage.database import DB_PATH

logger = logging.getLogger(__name__)


class RecoveryExecutor:
    """Executes manually approved, allowlisted recovery actions over SSH."""

    # Strictly allowlisted action keys mapped to bounded, non-destructive RHEL commands.
    ALLOWLISTED_COMMANDS = {
        "relax_spectre_tolerances": (
            "mkdir -p /home/work/cadenceai_recovery && "
            "printf 'recoveryOpts options reltol=1e-2 homotopy=all\\n' "
            "> /home/work/cadenceai_recovery/spectre_convergence.scs && "
            "cat /home/work/cadenceai_recovery/spectre_convergence.scs"
        ),
        "highlight_drc_markers": (
            "mkdir -p /home/work/cadenceai_recovery && "
            "grep -E '(Total errors|[A-Z0-9_]+\\.[A-Z0-9_.]+:)' /home/work/CDS.log "
            "| tail -n 25 > /home/work/cadenceai_recovery/drc_markers.txt && "
            "cat /home/work/cadenceai_recovery/drc_markers.txt"
        ),
        "inspect_lvs_probes": (
            "mkdir -p /home/work/cadenceai_recovery && "
            "head -n 40 /home/work/LVS/devbad.out /home/work/LVS/netbad.out "
            "/home/work/LVS/termbad.out /home/work/LVS/audit.out 2>/dev/null "
            "| tee /home/work/cadenceai_recovery/lvs_probes.txt"
        ),
        "check_schematic_connectivity": (
            "grep -iE '(floating|unconnected|pin)' /home/work/CDS.log | tail -n 20"
        ),
        "isolate_shorted_nets": (
            "grep -iE '(short|shorted)' /home/work/CDS.log | tail -n 20"
        ),
        "validate_skill_or_netlist_syntax": (
            "grep -iE '(syntax|parser|error)' /home/work/CDS.log | tail -n 20"
        ),
        "load_missing_skill_context": (
            "ls -la /home/work/.cdsinit ~/.cdsinit 2>/dev/null || echo 'No .cdsinit found'"
        ),
    }

    def __init__(
        self,
        db_path=DB_PATH,
        ssh_target: str = "cadence-rhel",
        timeout: int = 20,
    ):
        self.db_path = db_path
        self.ssh_target = ssh_target
        self.timeout = timeout
        self.manager = RecoveryManager(db_path=db_path)

    def _extract_action_key(self, proposed_action: str) -> str:
        """Extract the leading template key (before ':') from a proposed action."""
        if not isinstance(proposed_action, str) or ":" not in proposed_action:
            raise ValueError(
                "Proposed action does not specify an allowlisted action key."
            )
        return proposed_action.split(":", 1)[0].strip().lower()

    def _update_execution_record(
        self,
        repair_id: str,
        action_taken: str,
        verification_status: str,
        result: str,
    ) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                """
                UPDATE repair_history
                SET action_taken = ?,
                    verification_status = ?,
                    result = ?
                WHERE repair_id = ?
                """,
                (action_taken, verification_status, result, repair_id),
            )

    def execute_repair(self, repair_id: str, dry_run: bool = False) -> dict:
        """Execute an approved recovery action after enforcing safety checks."""
        repair = self.manager.get_repair(repair_id)
        if repair is None:
            raise ValueError(f"Repair record not found: {repair_id}")

        if repair["approval_status"] != "approved":
            raise PermissionError(
                f"Repair {repair_id} cannot execute because approval_status is "
                f"'{repair['approval_status']}'."
            )

        if repair["action_taken"] is not None:
            raise RuntimeError(
                f"Repair {repair_id} has already been executed."
            )

        action_key = self._extract_action_key(repair["proposed_action"])
        remote_command = self.ALLOWLISTED_COMMANDS.get(action_key)
        if remote_command is None:
            raise ValueError(
                f"Action '{action_key}' is not in the execution allowlist."
            )

        if dry_run:
            return {
                "repair_id": repair_id,
                "action_key": action_key,
                "status": "dry_run",
                "remote_command": remote_command,
            }

        ssh_cmd = [
            "ssh",
            "-o", "ConnectTimeout=10",
            self.ssh_target,
            remote_command,
        ]

        try:
            proc = subprocess.run(
                ssh_cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
        except subprocess.TimeoutExpired:
            result_msg = f"failed: SSH command timed out after {self.timeout}s"
            self._update_execution_record(
                repair_id=repair_id,
                action_taken=action_key,
                verification_status="execution_failed",
                result=result_msg,
            )
            logger.error("Repair %s failed: %s", repair_id, result_msg)
            return {
                "repair_id": repair_id,
                "action_key": action_key,
                "status": "failed",
                "verification_status": "execution_failed",
                "result": result_msg,
            }

        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()

        if proc.returncode == 0:
            snippet = stdout[:500] if stdout else "Command completed with no output."
            result_msg = f"success: {snippet}"
            verification_status = "pending_verification"
            exec_status = "executed"
            logger.info("Repair %s executed (%s).", repair_id, action_key)
        else:
            err_detail = stderr or stdout or "Unknown SSH error."
            result_msg = f"failed (exit {proc.returncode}): {err_detail[:500]}"
            verification_status = "execution_failed"
            exec_status = "failed"
            logger.error("Repair %s failed: %s", repair_id, result_msg)

        self._update_execution_record(
            repair_id=repair_id,
            action_taken=action_key,
            verification_status=verification_status,
            result=result_msg,
        )

        return {
            "repair_id": repair_id,
            "action_key": action_key,
            "status": exec_status,
            "verification_status": verification_status,
            "result": result_msg,
        }
