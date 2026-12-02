
import logging
from backend.monitors.ciw_monitor import CIWMonitor
from backend.core.event_processor import EventProcessor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

processor = EventProcessor()
monitor = CIWMonitor(processor)

print("Starting live Cadence CIW monitoring...")
print("Generate a CIW message in Virtuoso.")
print("Press Ctrl+C to stop.\n")

monitor.start()
