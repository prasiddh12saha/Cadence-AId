import logging
import subprocess
import time
from backend.core.events import (
    CadenceEvent,
    EventSource,
    EventSeverity,
)
from backend.core.event_processor import EventProcessor

logger = logging.getLogger(__name__)


class CIWMonitor:
    """Monitors Cadence CIW output and forwards events for processing."""

    def __init__(self, event_processor: EventProcessor):
        self.event_processor = event_processor
        self.is_running = False
        self.remote_log = "/home/work/CDS.log"
        self.ssh_target = "cadence-rhel"
        self.process = None
        self.max_retries = 3
        self.retry_delay = 5
        self.retry_count = 0

    def process_line(self, line: str) -> None:
        """Convert meaningful CIW output, warning, and error records into events."""

        message = line.strip()

        if not message:
            return

        # Ignore CIW input, timing, prompt, and internal control records.
        if message.startswith((r"\i", r"\t", r"\p", r"\a", r"\r", r"\#")):
            return

        # Process CIW output (\o), error (\e), and warning (\w) records.
        if not message.startswith((r"\o", r"\e", r"\w")):
            return

        prefix = message[:2]
        message = message[2:].strip()

        if not message:
            return

        upper_message = message.upper()

        if "FATAL" in upper_message:
            severity = EventSeverity.FATAL
        elif prefix == r"\e" or "ERROR" in upper_message:
            severity = EventSeverity.ERROR
        elif prefix == r"\w" or "WARNING" in upper_message or "WARN" in upper_message:
            severity = EventSeverity.WARNING
        else:
            severity = EventSeverity.INFO

        event = CadenceEvent(
            source=EventSource.CIW,
            severity=severity,
            event_type="ciw_message",
            message=message,
            raw_message=line,
        )

        self.event_processor.publish(event)

        logger.info(
            "CIW event published | Severity: %s | Event ID: %s",
            severity,
            event.event_id
        )

    def start(self) -> None:
        """Stream CIW logs with controlled SSH reconnection."""

        if self.is_running:
            logger.warning("CIW monitor is already running.")
            return

        self.is_running = True
        self.retry_count = 0

        command = [
            "ssh",
            "-o", "ConnectTimeout=10",
            "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=3",
            self.ssh_target,
            "tail",
            "-n", "0",
            "-f",
            self.remote_log
        ]

        try:
            while self.is_running:
                try:
                    logger.info(
                        "Connecting to remote CIW log... "
                        "(Attempt %s)",
                        self.retry_count + 1
                    )

                    self.process = subprocess.Popen(
                        command,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1
                    )

                    logger.info("Live CIW monitoring started.")

                    for line in self.process.stdout:
                        if not self.is_running:
                            break

                        self.process_line(line)

                    return_code = self.process.wait()

                    if not self.is_running:
                        break

                    if return_code == 0:
                        logger.warning("CIW log stream ended.")
                    else:
                        logger.error(
                            "CIW SSH stream exited with code %s",
                            return_code
                        )

                    self.retry_count += 1

                    if self.retry_count > self.max_retries:
                        logger.error(
                            "Maximum SSH retries exceeded. "
                            "Stopping CIW monitor."
                        )
                        break

                    logger.warning(
                        "Reconnecting in %s seconds...",
                        self.retry_delay
                    )

                    time.sleep(self.retry_delay)

                except Exception:
                    logger.exception("CIW connection attempt failed.")

                    self.retry_count += 1

                    if self.retry_count > self.max_retries:
                        break

                    time.sleep(self.retry_delay)

        except KeyboardInterrupt:
            logger.info("CIW monitoring interrupted by user.")

        finally:
            self.stop()

    def stop(self) -> None:
        """Stop the remote log stream."""

        self.is_running = False

        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait()

        self.process = None
        logger.info("CIW monitor stopped.")
