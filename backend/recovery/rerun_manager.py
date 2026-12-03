import logging
import re
import sqlite3
import subprocess

from backend.monitors.drc_monitor import (
    DRC_RULE_PATTERN,
    DRC_TOTAL_ERRORS_PATTERN,
)
from backend.recovery.recovery_manager import RecoveryManager
from backend.storage.database import DB_PATH

logger = logging.getLogger(__name__)

RERUN_ATTEMPT_PATTERN = re.compile(r"\[rerun\s+(\d+)/(\d+)\]")


class RerunManager:
    """Triggers bounded post-repair verification reruns and updates repair_history."""

    # Allowlisted, bounded SSH commands keyed by original EventSource.
    ALLOWLISTED_RERUN_COMMANDS = {
        "simulation": (
            "tail -n 60 "
            "/home/disk/simulation/SIM_IC61/inverter_tb/"
            "spectre/schematic/psf/spectre.out"
        ),
        "drc": (
            "grep -E '(Total errors|Total warnings|ivVerify|"
            "[A-Z][A-Z0-9_.]*\\.[A-Z0-9_.]+:)' /home/work/CDS.log | tail -n 40"
        ),
        "lvs": "cat /home/work/LVS/si.out 2>/dev/null",
        "ciw": "tail -n 40 /home/work/CDS.log",
    }

    def __init__(
        self,
        db_path=DB_PATH,
        ssh_target: str = "cadence-rhel",
        timeout: int = 30,
        max_retries: int = 2,
    ):
        if max_retries < 1:
            raise ValueError("max_retries must be at least 1.")
        self.db_path = db_path
        self.ssh_target = ssh_target
        self.timeout = timeout
        self.max_retries = max_retries
        self.manager = RecoveryManager(db_path=db_path)

    def _get_event_source(self, event_id: str) -> str:
        """Fetch the source of the original event linked to a repair."""
        with sqlite3.connect(self.db_path) as connection:
            row = connection.execute(
                "SELECT source FROM events WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Linked event not found: {event_id}")
            return row[0].strip().lower()

    def _get_attempt_count(self, result_text: str | None) -> int:
        """Extract the number of prior rerun attempts from repair_history.result."""
        if not result_text:
            return 0
        match = RERUN_ATTEMPT_PATTERN.search(result_text)
        return int(match.group(1)) if match else 0

    def _update_verification(
        self,
        repair_id: str,
        verification_status: str,
        result: str,
    ) -> None:
        with sqlite3.connect(self.db_path) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                """
                UPDATE repair_history
                SET verification_status = ?,
                    result = ?
                WHERE repair_id = ?
                """,
                (verification_status, result, repair_id),
            )

    def evaluate_output(self, source: str, output: str) -> tuple[str, str]:
        """Classify post-repair rerun output into (status, reason)."""
        text = (output or "").strip()
        if not text:
            return "inconclusive", "No verification output returned."

        upper = text.upper()
        src = source.strip().lower()

        if src == "lvs":
            if "TERMINATED ABNORMALLY" in upper or "FATAL" in upper:
                return "failed", "LVS rerun terminated abnormally."
            if "THE NET-LISTS MATCH." in upper:
                return "verified", "LVS passed: The net-lists match."
            if "THE NET-LISTS FAILED TO MATCH." in upper:
                return "failed", "LVS mismatch persists after repair."
            return "inconclusive", "LVS output did not contain a clear verdict."

        if src == "drc":
            if "IVVERIFY TERMINATED ABNORMALLY" in upper or "DIVA DRC FAILED" in upper:
                return "failed", "Diva DRC terminated abnormally."

            # Inspect lines in reverse so the latest DRC summary takes precedence.
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            for line in reversed(lines):
                cleaned = line[2:].strip() if line.startswith((r"\o", r"\e", r"\w")) else line
                err_match = DRC_TOTAL_ERRORS_PATTERN.search(cleaned)
                if err_match:
                    count = int(err_match.group(1))
                    if count == 0:
                        return "verified", "DRC clean: Total errors found: 0."
                    return "failed", f"DRC still reports {count} error(s)."

            for line in lines:
                cleaned = line[2:].strip() if line.startswith((r"\o", r"\e", r"\w")) else line
                if DRC_RULE_PATTERN.match(cleaned):
                    return "failed", f"DRC rule violation persists: {cleaned[:160]}"

            return "inconclusive", "No DRC summary or rule verdict found."

        if src == "simulation":
            if (
                "ERROR (SPECTRE-" in upper
                or "ERROR FROM SPECTRE" in upper
                or "FATAL ERROR" in upper
            ):
                return "failed", "Spectre rerun still contains simulation errors."
            if (
                "SPECTRE COMPLETES WITH 0 ERRORS" in upper
                or "TOTAL TIME REQUIRED FOR" in upper
            ):
                return "verified", "Spectre simulation completed with 0 errors."
            return "inconclusive", "Spectre output lacked a completion summary."

        if src == "ciw":
            if "FATAL" in upper or "ERROR" in upper:
                return "failed", "CIW output still contains ERROR/FATAL entries."
            return "verified", "CIW output shows no ERROR/FATAL entries."

        return "inconclusive", f"Unsupported verification source '{src}'."

    def rerun_and_verify(
        self,
        repair_id: str,
        dry_run: bool = False,
    ) -> dict:
        """Run post-repair verification over SSH and update repair_history."""
        repair = self.manager.get_repair(repair_id)
        if repair is None:
            raise ValueError(f"Repair record not found: {repair_id}")

        if repair["approval_status"] != "approved":
            raise PermissionError(
                f"Repair {repair_id} cannot be verified because approval_status "
                f"is '{repair['approval_status']}'."
            )

        if repair["action_taken"] is None:
            raise RuntimeError(
                f"Repair {repair_id} has not been executed yet."
            )

        if repair["verification_status"] == "verified":
            raise RuntimeError(
                f"Repair {repair_id} is already verified."
            )

        prior_attempts = self._get_attempt_count(repair["result"])
        if (
            repair["verification_status"] == "escalated_manual"
            or prior_attempts >= self.max_retries
        ):
            raise RuntimeError(
                f"Repair {repair_id} exceeded max rerun retries ({self.max_retries}) "
                f"and is escalated for manual review."
            )

        source = self._get_event_source(repair["event_id"])
        remote_command = self.ALLOWLISTED_RERUN_COMMANDS.get(source)
        if remote_command is None:
            raise ValueError(
                f"No allowlisted rerun command configured for source '{source}'."
            )

        attempt = prior_attempts + 1

        if dry_run:
            return {
                "repair_id": repair_id,
                "source": source,
                "attempt": attempt,
                "max_retries": self.max_retries,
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
            status = (
                "escalated_manual" if attempt >= self.max_retries else "failed"
            )
            result_msg = (
                f"[rerun {attempt}/{self.max_retries}] {status}: "
                f"SSH verification timed out after {self.timeout}s."
            )
            self._update_verification(repair_id, status, result_msg)
            logger.error("Verification timed out for repair %s.", repair_id)
            return {
                "repair_id": repair_id,
                "source": source,
                "attempt": attempt,
                "max_retries": self.max_retries,
                "verification_status": status,
                "result": result_msg,
            }

        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()

        if proc.returncode != 0:
            eval_status = "failed"
            reason = (
                f"SSH verification exited with code {proc.returncode}: "
                f"{(stderr or stdout or 'Unknown error')[:300]}"
            )
        else:
            eval_status, reason = self.evaluate_output(source, stdout)

        if eval_status != "verified" and attempt >= self.max_retries:
            final_status = "escalated_manual"
            result_msg = (
                f"[rerun {attempt}/{self.max_retries}] escalated_manual: "
                f"max retries reached; last outcome ({eval_status}): {reason}"
            )
        else:
            final_status = eval_status
            result_msg = (
                f"[rerun {attempt}/{self.max_retries}] {final_status}: {reason}"
            )

        self._update_verification(repair_id, final_status, result_msg)
        logger.info(
            "Verification complete | Repair ID: %s | Status: %s | Attempt: %s/%s",
            repair_id,
            final_status,
            attempt,
            self.max_retries,
        )

        return {
            "repair_id": repair_id,
            "source": source,
            "attempt": attempt,
            "max_retries": self.max_retries,
            "verification_status": final_status,
            "result": result_msg,
        }
