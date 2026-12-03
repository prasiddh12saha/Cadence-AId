import logging
import re
import subprocess
import time

from backend.core.events import CadenceEvent, EventSource, EventSeverity
from backend.core.event_processor import EventProcessor

logger = logging.getLogger(__name__)

DRC_RULE_PATTERN = re.compile(
    r"^(?:Rule\s+)?([A-Z][A-Z0-9_.]*\.[A-Z0-9_.]+)\s*:\s*(.+)$"
)
DRC_TOTAL_ERRORS_PATTERN = re.compile(
    r"Total\s+errors\s+(?:found\s*)?:\s*(\d+)", re.IGNORECASE
)
DRC_TOTAL_WARNINGS_PATTERN = re.compile(
    r"Total\s+warnings\s+(?:found\s*)?:\s*(\d+)", re.IGNORECASE
)


class DRCMonitor:
    """Monitor Diva DRC output in Cadence CIW logs over SSH."""

    def __init__(self, event_processor: EventProcessor):
        self.event_processor = event_processor
        self.is_running = False
        self.remote_log = "/home/work/CDS.log"
        self.ssh_target = "cadence-rhel"
        self.process = None
        self.max_retries = 3
        self.retry_delay = 5
        self.retry_count = 0

    def _publish_event(
        self,
        severity: EventSeverity,
        event_type: str,
        message: str,
        raw_message: str,
        metadata: dict | None = None,
    ) -> None:
        event = CadenceEvent(
            source=EventSource.DRC,
            severity=severity,
            event_type=event_type,
            message=message,
            raw_message=raw_message,
            metadata=metadata or {},
        )
        self.event_processor.publish(event)
        logger.info(
            "DRC event published | Type: %s | Severity: %s | Event ID: %s",
            event_type,
            severity,
            event.event_id,
        )

    def process_line(self, line: str) -> None:
        """Parse a single line of Diva DRC / CIW output into a structured event."""
        raw = line.rstrip("\r\n")
        message = raw.strip()
        if not message:
            return

        if message.startswith((r"\i", r"\t", r"\p")):
            return

        if message.startswith((r"\o", r"\e", r"\w")):
            message = message[2:].strip()
            if not message:
                return

        upper = message.upper()

        if "IVVERIFY TERMINATED ABNORMALLY" in upper or "DIVA DRC FAILED" in upper:
            self._publish_event(
                severity=EventSeverity.FATAL,
                event_type="drc_tool_error",
                message=message,
                raw_message=raw,
            )
            return

        err_match = DRC_TOTAL_ERRORS_PATTERN.search(message)
        if err_match:
            error_count = int(err_match.group(1))
            severity = (
                EventSeverity.ERROR if error_count > 0 else EventSeverity.INFO
            )
            event_type = (
                "drc_violation_summary" if error_count > 0 else "drc_clean"
            )
            self._publish_event(
                severity=severity,
                event_type=event_type,
                message=message,
                raw_message=raw,
                metadata={"error_count": error_count},
            )
            return

        warn_match = DRC_TOTAL_WARNINGS_PATTERN.search(message)
        if warn_match:
            warning_count = int(warn_match.group(1))
            if warning_count > 0:
                self._publish_event(
                    severity=EventSeverity.WARNING,
                    event_type="drc_warning_summary",
                    message=message,
                    raw_message=raw,
                    metadata={"warning_count": warning_count},
                )
            return

        rule_match = DRC_RULE_PATTERN.match(message)
        if rule_match:
            rule_id = rule_match.group(1)
            description = rule_match.group(2).strip()
            count_match = re.search(r"\((\d+)\s+error", description, re.IGNORECASE)
            violation_count = int(count_match.group(1)) if count_match else 1
            self._publish_event(
                severity=EventSeverity.ERROR,
                event_type="drc_violation",
                message=f"{rule_id}: {description}",
                raw_message=raw,
                metadata={
                    "rule_id": rule_id,
                    "description": description,
                    "violation_count": violation_count,
                },
            )
            return

        if "DRC" in upper or "IVDRC" in upper or "IVVERIFY" in upper:
            if "ERROR" in upper:
                self._publish_event(
                    severity=EventSeverity.ERROR,
                    event_type="drc_runtime_error",
                    message=message,
                    raw_message=raw,
                )
            elif "WARNING" in upper:
                self._publish_event(
                    severity=EventSeverity.WARNING,
                    event_type="drc_runtime_warning",
                    message=message,
                    raw_message=raw,
                )

    def start(self) -> None:
        """Stream remote log over SSH and monitor Diva DRC output."""
        if self.is_running:
            logger.warning("DRC monitor is already running.")
            return

        self.is_running = True
        self.retry_count = 0

        command = [
            "ssh",
            "-o", "ConnectTimeout=10",
            "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=3",
            self.ssh_target,
            "tail", "-n", "0", "-f", self.remote_log,
        ]

        try:
            while self.is_running:
                try:
                    logger.info(
                        "Connecting to DRC log stream... Attempt %s",
                        self.retry_count + 1,
                    )
                    self.process = subprocess.Popen(
                        command,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                    )
                    logger.info("Live DRC monitoring started.")

                    for line in self.process.stdout:
                        if not self.is_running:
                            break
                        self.process_line(line)

                    return_code = self.process.wait()
                    if not self.is_running:
                        break

                    logger.error(
                        "DRC SSH stream exited with code %s", return_code
                    )
                    self.retry_count += 1
                    if self.retry_count > self.max_retries:
                        logger.error("Maximum SSH retries exceeded for DRC monitor.")
                        break
                    time.sleep(self.retry_delay)

                except Exception:
                    logger.exception("DRC connection attempt failed.")
                    self.retry_count += 1
                    if self.retry_count > self.max_retries:
                        break
                    time.sleep(self.retry_delay)
        except KeyboardInterrupt:
            logger.info("DRC monitoring interrupted by user.")
        finally:
            self.stop()

    def stop(self) -> None:
        """Stop the remote DRC log stream."""
        self.is_running = False
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait()
        self.process = None
        logger.info("DRC monitor stopped.")
