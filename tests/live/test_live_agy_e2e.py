import logging

from backend.core.event_processor import EventProcessor
from backend.diagnostics.agy_bridge import AGYBridge
from backend.monitors.ciw_monitor import CIWMonitor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

bridge = AGYBridge(timeout=300)
processor = EventProcessor(agy_bridge=bridge)
monitor = CIWMonitor(processor)

print("Starting live CIW + AGY end-to-end monitoring...")
print("Trigger an unknown ERROR in Virtuoso CIW, wait for AGY diagnosis to finish, then press Ctrl+C.\n")

monitor.start()
