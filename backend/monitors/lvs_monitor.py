import hashlib
import logging
import re
import subprocess
import time

from backend.core.events import CadenceEvent, EventSource, EventSeverity
from backend.core.event_processor import EventProcessor

logger = logging.getLogger(__name__)


class LVSMonitor:
    """Monitor and parse Diva LVS comparison reports (/home/work/LVS/si.out)."""

    def __init__(self, event_processor: EventProcessor):
        self.event_processor = event_processor
        self.is_running = False
        self.remote_report = "/home/work/LVS/si.out"
        self.ssh_target = "cadence-rhel"
        self.poll_interval = 3.0
        self.max_retries = 3
        self.retry_delay = 5
        self.retry_count = 0
        self._last_report_hash: str | None = None

    def _publish_event(
        self,
        severity: EventSeverity,
        event_type: str,
        message: str,
        raw_message: str,
        metadata: dict | None = None,
    ) -> None:
        event = CadenceEvent(
            source=EventSource.LVS,
            severity=severity,
            event_type=event_type,
            message=message,
            raw_message=raw_message,
            metadata=metadata or {},
        )
        self.event_processor.publish(event)
        logger.info(
            "LVS event published | Type: %s | Severity: %s | Event ID: %s",
            event_type,
            severity,
            event.event_id,
        )

    def parse_report(self, report_text: str) -> dict:
        """Parse a complete Diva LVS si.out report and emit structured events."""
        text = report_text.strip()
        if not text:
            return {"status": "empty"}

        upper = text.upper()

        summary = self._extract_summary_counts(text)
        missing_rule_devices = self._extract_missing_rule_devices(text)
        probe_diagnostics = self._extract_probe_diagnostics(text)

        metadata = {
            "summary": summary,
            "missing_rule_devices": missing_rule_devices,
            "probe_diagnostics": probe_diagnostics,
        }

        if "TERMINATED ABNORMALLY" in upper or "FATAL" in upper:
            self._publish_event(
                severity=EventSeverity.FATAL,
                event_type="lvs_tool_error",
                message="Diva LVS comparison terminated abnormally.",
                raw_message=text,
                metadata=metadata,
            )
            return {"status": "fatal", **metadata}

        if "THE NET-LISTS MATCH." in upper:
            self._publish_event(
                severity=EventSeverity.INFO,
                event_type="lvs_clean",
                message="LVS passed: The net-lists match.",
                raw_message=text,
                metadata=metadata,
            )
            return {"status": "matched", **metadata}

        if "THE NET-LISTS FAILED TO MATCH." in upper:
            detail_parts = ["LVS failed: The net-lists failed to match."]
            if missing_rule_devices:
                detail_parts.append(
                    f"Devices in netlist not in LVS rules: {', '.join(missing_rule_devices)}."
                )
            if summary:
                detail_parts.append(
                    f"Unmatched instances (layout/schematic): "
                    f"{summary.get('unmatched_instances_layout', '?')}/"
                    f"{summary.get('unmatched_instances_schematic', '?')}; "
                    f"unmatched nets: "
                    f"{summary.get('unmatched_nets_layout', '?')}/"
                    f"{summary.get('unmatched_nets_schematic', '?')}; "
                    f"size errors: "
                    f"{summary.get('size_errors_layout', 0)}/"
                    f"{summary.get('size_errors_schematic', 0)}."
                )
            if probe_diagnostics:
                detail_parts.append(
                    "Probe findings: " + " | ".join(probe_diagnostics[:5])
                )

            self._publish_event(
                severity=EventSeverity.ERROR,
                event_type="lvs_mismatch",
                message=" ".join(detail_parts),
                raw_message=text,
                metadata=metadata,
            )
            return {"status": "mismatch", **metadata}

        if "ERROR" in upper:
            self._publish_event(
                severity=EventSeverity.ERROR,
                event_type="lvs_runtime_error",
                message="LVS report contains errors.",
                raw_message=text,
                metadata=metadata,
            )
            return {"status": "error", **metadata}

        return {"status": "unknown", **metadata}

    def _extract_summary_counts(self, text: str) -> dict:
        """Extract layout vs schematic mismatch counts from Diva si.out table."""
        counts: dict[str, int] = {}
        patterns = {
            "unmatched_instances": r"un-matched\s+(\d+)\s+(\d+)",
            "rewired_instances": r"rewired\s+(\d+)\s+(\d+)",
            "size_errors": r"size errors\s+(\d+)\s+(\d+)",
        }
        parts = re.split(r"\n\s*nets\s*\n", text, maxsplit=1)
        inst_block = parts[0]
        nets_block = parts[1] if len(parts) > 1 else ""

        for key, pat in patterns.items():
            m = re.search(pat, inst_block)
            if m:
                counts[f"{key}_layout"] = int(m.group(1))
                counts[f"{key}_schematic"] = int(m.group(2))

        if nets_block:
            m_net = re.search(r"un-matched\s+(\d+)\s+(\d+)", nets_block)
            if m_net:
                counts["unmatched_nets_layout"] = int(m_net.group(1))
                counts["unmatched_nets_schematic"] = int(m_net.group(2))

        return counts

    def _extract_missing_rule_devices(self, text: str) -> list[str]:
        """Extract devices present in netlist but missing from LVS rule deck."""
        match = re.search(
            r"Devices in the netlist but not in the rules:\s*\n((?:\s+\S+.*\n)+)",
            text,
        )
        if not match:
            return []
        devices: list[str] = []
        for line in match.group(1).splitlines():
            devices.extend(line.strip().split())
        return devices

    def _extract_probe_diagnostics(self, text: str) -> list[str]:
        """Extract diagnostic '?' lines from devbad/netbad/termbad/audit sections."""
        diagnostics: list[str] = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("?"):
                diagnostics.append(stripped.lstrip("?").strip())
        return diagnostics

    def check_once(self) -> dict | None:
        """Fetch remote si.out over SSH and parse if it changed since last check."""
        command = [
            "ssh",
            "-o", "ConnectTimeout=10",
            self.ssh_target,
            f"cat {self.remote_report} 2>/dev/null",
        ]
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0 or not result.stdout.strip():
            return None

        content = result.stdout
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if digest == self._last_report_hash:
            return None

        self._last_report_hash = digest
        return self.parse_report(content)

    def start(self) -> None:
        """Poll remote LVS report over SSH and publish events on new runs."""
        if self.is_running:
            logger.warning("LVS monitor is already running.")
            return

        self.is_running = True
        self.retry_count = 0
        logger.info("Live LVS monitoring started on %s", self.remote_report)

        try:
            while self.is_running:
                try:
                    self.check_once()
                    self.retry_count = 0
                    time.sleep(self.poll_interval)
                except Exception:
                    logger.exception("LVS polling attempt failed.")
                    self.retry_count += 1
                    if self.retry_count > self.max_retries:
                        logger.error("Maximum SSH retries exceeded for LVS monitor.")
                        break
                    time.sleep(self.retry_delay)
        except KeyboardInterrupt:
            logger.info("LVS monitoring interrupted by user.")
        finally:
            self.stop()

    def stop(self) -> None:
        """Stop polling the remote LVS report."""
        self.is_running = False
        logger.info("LVS monitor stopped.")
