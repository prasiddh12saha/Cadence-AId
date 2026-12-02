
from unittest.mock import MagicMock

from backend.monitors.ciw_monitor import CIWMonitor
from backend.core.events import EventSeverity


def test_ciw_control_records_are_ignored():
    processor = MagicMock()
    monitor = CIWMonitor(processor)

    monitor.process_line(r"\i printf('test')")
    monitor.process_line(r"\t t")
    monitor.process_line(r"\p >")

    processor.publish.assert_not_called()


def test_ciw_output_creates_info_event():
    processor = MagicMock()
    monitor = CIWMonitor(processor)

    monitor.process_line(r"\o CADENCEAI_LIVE_INFO_TEST")

    processor.publish.assert_called_once()
    event = processor.publish.call_args[0][0]

    assert event.message == "CADENCEAI_LIVE_INFO_TEST"
    assert event.severity == EventSeverity.INFO


def test_ciw_error_is_classified_correctly():
    processor = MagicMock()
    monitor = CIWMonitor(processor)

    monitor.process_line(r"\o ERROR: CellView not found")

    processor.publish.assert_called_once()
    event = processor.publish.call_args[0][0]

    assert event.severity == EventSeverity.ERROR
