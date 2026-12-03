import sqlite3
from uuid import uuid4

from backend.storage.database import DB_PATH


class RecoveryManager:
    """Manages recovery proposals and manual approval gates in SQLite."""

    # Allowlisted recovery templates mapped by diagnosed issue.
    ACTION_TEMPLATES = {
        "convergence_failure": (
            "relax_spectre_tolerances: Rerun Spectre with reltol=1e-2 "
            "and homotopy=all for DC convergence."
        ),
        "drc_violation": (
            "highlight_drc_markers: Inspect Diva DRC error markers in layout "
            "and rerun Verify -> DRC after spacing/width adjustment."
        ),
        "lvs_mismatch": (
            "inspect_lvs_probes: Review devbad.out, netbad.out, and LVS rule "
            "deck device mappings, then rerun Verify -> LVS."
        ),
        "floating_pin": (
            "check_schematic_connectivity: Locate unconnected net/pin in "
            "schematic, tie or terminate properly, and run Check and Save."
        ),
        "short_circuit": (
            "isolate_shorted_nets: Trace shorted nodes in schematic/layout "
            "and remove unintended net bridge."
        ),
        "syntax_error": (
            "validate_skill_or_netlist_syntax: Inspect offending line for "
            "missing delimiters or invalid SKILL/Spectre syntax."
        ),
        "undefined_function": (
            "load_missing_skill_context: Verify required Cadence context/SKILL "
            "file is loaded in .cdsinit before retrying."
        ),
    }

    DEFAULT_ACTION = (
        "manual_investigation: Review diagnostic logs and apply a verified fix."
    )

    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path

    def build_proposed_action(self, diagnosis: str) -> str:
        """Map a diagnosed issue name to a bounded recovery template."""
        key = diagnosis.strip().lower()
        return self.ACTION_TEMPLATES.get(key, self.DEFAULT_ACTION)

    def propose_repair(
        self,
        event_id: str,
        diagnosis: str,
        proposed_action: str | None = None,
    ) -> dict:
        """Create a pending recovery proposal linked to an existing event."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("event_id must be a non-empty string.")
        if not isinstance(diagnosis, str) or not diagnosis.strip():
            raise ValueError("diagnosis must be a non-empty string.")

        action = (
            proposed_action.strip()
            if isinstance(proposed_action, str) and proposed_action.strip()
            else self.build_proposed_action(diagnosis)
        )

        repair_id = str(uuid4())

        with sqlite3.connect(self.db_path) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                """
                INSERT INTO repair_history (
                    repair_id,
                    event_id,
                    diagnosis,
                    proposed_action,
                    action_taken,
                    approval_status,
                    verification_status,
                    result
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    repair_id,
                    event_id.strip(),
                    diagnosis.strip(),
                    action,
                    None,
                    "pending",
                    "not_started",
                    None,
                ),
            )

        return {
            "repair_id": repair_id,
            "event_id": event_id.strip(),
            "diagnosis": diagnosis.strip(),
            "proposed_action": action,
            "approval_status": "pending",
            "verification_status": "not_started",
        }

    def get_repair(self, repair_id: str) -> dict | None:
        """Retrieve a single repair record by repair_id."""
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute(
                "SELECT * FROM repair_history WHERE repair_id = ?",
                (repair_id,),
            ).fetchone()
            return dict(row) if row else None

    def get_pending_repairs(self) -> list[dict]:
        """Retrieve all recovery proposals awaiting manual approval."""
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT *
                FROM repair_history
                WHERE approval_status = 'pending'
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def review_repair(self, repair_id: str, decision: str) -> dict:
        """Approve or reject a pending recovery proposal."""
        if decision not in ("approve", "reject"):
            raise ValueError("Decision must be 'approve' or 'reject'.")

        new_status = "approved" if decision == "approve" else "rejected"

        with sqlite3.connect(self.db_path) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            cursor = connection.execute(
                """
                UPDATE repair_history
                SET approval_status = ?
                WHERE repair_id = ?
                  AND approval_status = 'pending'
                """,
                (new_status, repair_id),
            )

            if cursor.rowcount == 0:
                raise ValueError(
                    "Repair proposal not found or is not awaiting approval."
                )

        return {
            "repair_id": repair_id,
            "approval_status": new_status,
        }

    def get_repair_history(self, limit: int = 20) -> list[dict]:
        """Retrieve stored repair records for auditing."""
        with sqlite3.connect(self.db_path) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT *
                FROM repair_history
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]
