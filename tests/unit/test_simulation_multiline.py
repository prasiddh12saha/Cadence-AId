
import pytest

from backend.monitors.simulation_monitor import SimulationMonitor
from backend.core.events import EventSeverity


class MockEventProcessor:
    def __init__(self):
        self.events = []

    def publish(self, event):
        self.events.append(event)
        return 1


@pytest.fixture
def monitor():
    processor = MockEventProcessor()
    simulation_monitor = SimulationMonitor(processor)
    return simulation_monitor, processor


def test_multiline_warning(monitor):
    simulation_monitor, processor = monitor

    simulation_monitor.process_line("Warning from spectre.")
    assert len(processor.events) == 0

    simulation_monitor.process_line(
        "WARNING (SPECTRE-16707): Only tran supports psfxl format."
    )

    assert len(processor.events) == 1
    assert processor.events[0].severity == EventSeverity.WARNING
    assert "SPECTRE-16707" in processor.events[0].message


def test_multiline_notice(monitor):
    simulation_monitor, processor = monitor

    simulation_monitor.process_line(
        "Notice from spectre at time = 1 ns."
    )
    assert len(processor.events) == 0

    simulation_monitor.process_line(
        "Found trapezoidal ringing on node Y."
    )

    assert len(processor.events) == 1
    assert processor.events[0].severity == EventSeverity.INFO
    assert "trapezoidal ringing" in processor.events[0].message


def test_standalone_error_code(monitor):
    simulation_monitor, processor = monitor

    simulation_monitor.process_line(
        "ERROR (SPECTRE-12345): Test error"
    )

    assert len(processor.events) == 1
    assert processor.events[0].severity == EventSeverity.ERROR
