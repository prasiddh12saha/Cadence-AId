import logging

from backend.core.event_processor import EventProcessor
from backend.monitors.drc_monitor import DRCMonitor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

processor = EventProcessor()
monitor = DRCMonitor(processor)

print("Starting live DRC monitoring on /home/work/CDS.log...")
print("Run Verify -> DRC in Virtuoso, or enter a test printf() in CIW.")
print("Press Ctrl+C after the DRC event is captured.")

monitor.start()
