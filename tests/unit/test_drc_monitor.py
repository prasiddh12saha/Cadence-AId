from backend.core.events import CadenceEvent, EventSource, EventSeverity
from backend.monitors.drc_monitor import DRCMonitor


class DummyProcessor:
    def __init__(self):
        self.events: list[CadenceEvent] = []

    def publish(self, event: CadenceEvent) -> int:
        self.events.append(event)
        return 1


def test_drc_monitor_parses_rule_violation():
    processor = DummyProcessor()
    monitor = DRCMonitor(processor)

    monitor.process_line(
        r"\o OXIDER.W.1.1: Oxide resistor width must be >= 0.2 um"
    )

    assert len(processor.events) == 1
    ev = processor.events[0]
    assert ev.source == EventSource.DRC
    assert ev.severity == EventSeverity.ERROR
    assert ev.event_type == "drc_violation"
    assert ev.metadata["rule_id"] == "OXIDER.W.1.1"
    assert ev.metadata["violation_count"] == 1


def test_drc_monitor_parses_rule_with_count():
    processor = DummyProcessor()
    monitor = DRCMonitor(processor)

    monitor.process_line(
        r"\o Rule POLY.SP.2.DFM: Poly gate spacing < 0.14 um (4 errors)"
    )

    assert len(processor.events) == 1
    ev = processor.events[0]
    assert ev.metadata["rule_id"] == "POLY.SP.2.DFM"
    assert ev.metadata["violation_count"] == 4


def test_drc_monitor_parses_clean_and_error_summaries():
    processor = DummyProcessor()
    monitor = DRCMonitor(processor)

    monitor.process_line(r"\o Total errors found: 0")
    monitor.process_line(r"\o Total errors found: 3")
    monitor.process_line(r"\o Total warnings found: 2")

    assert len(processor.events) == 3
    assert processor.events[0].severity == EventSeverity.INFO
    assert processor.events[0].event_type == "drc_clean"
    assert processor.events[0].metadata["error_count"] == 0

    assert processor.events[1].severity == EventSeverity.ERROR
    assert processor.events[1].event_type == "drc_violation_summary"
    assert processor.events[1].metadata["error_count"] == 3

    assert processor.events[2].severity == EventSeverity.WARNING
    assert processor.events[2].event_type == "drc_warning_summary"
    assert processor.events[2].metadata["warning_count"] == 2


def test_drc_monitor_parses_fatal_and_ignores_ciw_inputs():
    processor = DummyProcessor()
    monitor = DRCMonitor(processor)

    monitor.process_line(r"\i ivDRC()")
    monitor.process_line(r"\p >")
    monitor.process_line(r"\o *****  ivVerify terminated abnormally  *****")

    assert len(processor.events) == 1
    assert processor.events[0].severity == EventSeverity.FATAL
    assert processor.events[0].event_type == "drc_tool_error"
