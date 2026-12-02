
import logging

from backend.core.event_processor import EventProcessor
from backend.monitors.simulation_monitor import SimulationMonitor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

processor = EventProcessor()
monitor = SimulationMonitor(processor)

print("Starting live Spectre monitoring...")
print("Now rerun inverter_tb in Cadence ADE L.")
print("Press Ctrl+C after simulation output is captured.")

monitor.start()
