
from unittest.mock import MagicMock

from backend.monitors.ciw_monitor import CIWMonitor
from backend.core.events import EventSeverity, EventSource


def test_ciw_error_event_delivery():
    # Create a fresh mock processor for this test
    mock_processor = MagicMock()

    # Initialize monitor
    monitor = CIWMonitor(mock_processor)

    # Simulate a CIW error message
    monitor.process_line(r"\o ERROR: Unable to open cellView")

    # Verify event publication
    mock_processor.publish.assert_called_once()

    # Retrieve the published event
    event = mock_processor.publish.call_args[0][0]

    # Verify event properties
    assert event.source == EventSource.CIW
    assert event.severity == EventSeverity.ERROR
    assert event.message == "ERROR: Unable to open cellView"
