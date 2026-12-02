
import pytest

from backend.monitors.simulation_monitor import SimulationMonitor
from backend.core.events import EventSeverity


class MockEventProcessor:
    def __init__(self):
        self.events = []

    def publish(self, event):
        self.events.append(event)
        return 1


@pytest.mark.parametrize(
    "lines, expected",
    [
        (["Warning from spectre.", "Diagnostic details"], EventSeverity.WARNING),
        (["WARNING (SPECTRE-16707): Test warning"], EventSeverity.WARNING),
        (["Error from spectre.", "Diagnostic details"], EventSeverity.ERROR),
        (["ERROR (SPECTRE-12345): Test error"], EventSeverity.ERROR),
        (["Fatal error during simulation", "Diagnostic details"], EventSeverity.FATAL),
        (["Notice from spectre at time = 1 ns", "Diagnostic details"], EventSeverity.INFO),
        (["tran: time = 30.01 ns (3 %)"], None),
    ],
)
def test_simulation_event_classification(lines, expected):
    processor = MockEventProcessor()
    monitor = SimulationMonitor(processor)

    for line in lines:
        monitor.process_line(line)

    if expected is None:
        assert len(processor.events) == 0
    else:
        assert len(processor.events) == 1
        assert processor.events[0].severity == expected
