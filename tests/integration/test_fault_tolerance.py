
from unittest.mock import patch

from backend.core.events import (
    CadenceEvent,
    EventSource,
    EventSeverity,
)
from backend.core.event_processor import EventProcessor


def test_event_processor_fault_tolerance():
    processor = EventProcessor()
    execution_log = []

    def failing_handler(event):
        execution_log.append("Handler 1")
        raise RuntimeError("Simulated handler failure")

    def successful_handler(event):
        execution_log.append("Handler 2")

    def another_successful_handler(event):
        execution_log.append("Handler 3")

    processor.register_handler(failing_handler)
    processor.register_handler(successful_handler)
    processor.register_handler(another_successful_handler)

    event = CadenceEvent(
        source=EventSource.CIW,
        severity=EventSeverity.ERROR,
        event_type="test_error",
        message="Testing fault tolerance",
    )

    # Prevent writes to the real database during this test.
    with (
        patch("backend.core.event_processor.save_event"),
        patch("backend.core.event_processor.save_diagnosis"),
    ):
        successful_count = processor.publish(event)

    assert execution_log == [
        "Handler 1",
        "Handler 2",
        "Handler 3",
    ]

    # Two built-in handlers + two successful custom handlers.
    assert successful_count == 4
