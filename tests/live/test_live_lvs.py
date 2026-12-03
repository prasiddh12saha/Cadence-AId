import logging

from backend.core.event_processor import EventProcessor
from backend.monitors.lvs_monitor import LVSMonitor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

processor = EventProcessor()
monitor = LVSMonitor(processor)

print("Starting live LVS monitoring on /home/work/LVS/si.out...")
print("Existing si.out will be captured immediately; rerun Verify -> LVS in Virtuoso to capture new runs.")
print("Press Ctrl+C after the LVS event is captured.")

monitor.start()
