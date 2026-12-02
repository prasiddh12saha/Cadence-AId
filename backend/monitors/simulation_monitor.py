
import logging
import subprocess
import time

from backend.core.events import CadenceEvent, EventSource, EventSeverity
from backend.core.event_processor import EventProcessor

logger = logging.getLogger(__name__)


class SimulationMonitor:
    """Monitor Spectre simulation output over SSH."""

    def __init__(self, event_processor: EventProcessor):
        self.event_processor = event_processor
        self.is_running = False
        self.remote_log = (
            "/home/disk/simulation/SIM_IC61/inverter_tb/"
            "spectre/schematic/psf/spectre.out"
        )
        self.ssh_target = "cadence-rhel"
        self.process = None
        self.max_retries = 3
        self.retry_delay = 5
        self.retry_count = 0
        self.pending_diagnostic = None

    def _publish_event(self, severity, message):
        event = CadenceEvent(
            source=EventSource.SIMULATION,
            severity=severity,
            event_type="spectre_diagnostic",
            message=message,
            raw_message=message,
        )

        self.event_processor.publish(event)

        logger.info(
            "Simulation event published | Severity: %s | Event ID: %s",
            severity,
            event.event_id,
        )

    def process_line(self, line: str) -> None:
        """Classify Spectre output and combine diagnostic lines."""

        message = line.strip()

        if not message:
            return

        upper = message.upper()

        # Ignore progress and routine summaries.
        if (
            upper.startswith("TRAN: TIME")
            or "TIME SPENT IN LICENSING" in upper
            or "PEAK MEMORY USED" in upper
            or "ELAPSED =" in upper
            or "CPU =" in upper
        ):
            return

        headers = {
            "WARNING FROM SPECTRE": EventSeverity.WARNING,
            "ERROR FROM SPECTRE": EventSeverity.ERROR,
            "NOTICE FROM SPECTRE": EventSeverity.INFO,
            "FATAL ERROR": EventSeverity.FATAL,
        }

        # A new header closes the previous diagnostic.
        for header, severity in headers.items():
            if upper.startswith(header):
                self._flush_pending()

                self.pending_diagnostic = {
                    "severity": severity,
                    "message": message,
                }
                return

        # Append the detail line and publish immediately.
        if self.pending_diagnostic:
            self.pending_diagnostic["message"] += "\n" + message
            self._flush_pending()
            return

        # Standalone diagnostic codes.
        if "WARNING (SPECTRE-" in upper:
            severity = EventSeverity.WARNING
        elif "ERROR (SPECTRE-" in upper:
            severity = EventSeverity.ERROR
        elif "FATAL" in upper:
            severity = EventSeverity.FATAL
        else:
            return

        self._publish_event(severity, message)

    def _flush_pending(self):
        """Publish a buffered diagnostic, if present."""

        if self.pending_diagnostic is None:
            return

        pending = self.pending_diagnostic
        self.pending_diagnostic = None

        self._publish_event(
            pending["severity"],
            pending["message"],
        )

    def start(self) -> None:
        """Stream Spectre output with SSH reconnection."""

        if self.is_running:
            logger.warning("Simulation monitor is already running.")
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
                        "Connecting to Spectre log... Attempt %s",
                        self.retry_count + 1,
                    )

                    self.process = subprocess.Popen(
                        command,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                    )

                    logger.info("Live Spectre monitoring started.")

                    for line in self.process.stdout:
                        if not self.is_running:
                            break
                        self.process_line(line)

                    return_code = self.process.wait()

                    if not self.is_running:
                        break

                    logger.error(
                        "Spectre SSH stream ended with code %s",
                        return_code,
                    )

                    self.retry_count += 1

                    if self.retry_count > self.max_retries:
                        logger.error("Maximum SSH retries exceeded.")
                        break

                    time.sleep(self.retry_delay)

                except Exception:
                    logger.exception("Spectre connection attempt failed.")
                    self.retry_count += 1

                    if self.retry_count > self.max_retries:
                        break

                    time.sleep(self.retry_delay)

        except KeyboardInterrupt:
            logger.info("Simulation monitoring interrupted by user.")

        finally:
            self._flush_pending()
            self.stop()

    def stop(self) -> None:
        """Stop the remote log stream."""

        self.is_running = False

        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait()

        self.process = None
        logger.info("Simulation monitor stopped.")
