from unittest.mock import MagicMock, patch

from backend.core.events import CadenceEvent, EventSource, EventSeverity
from backend.monitors.lvs_monitor import LVSMonitor


class DummyProcessor:
    def __init__(self):
        self.events: list[CadenceEvent] = []

    def publish(self, event: CadenceEvent) -> int:
        self.events.append(event)
        return 1


SAMPLE_LVS_MISMATCH = """@(#)$CDS: LVS version 6.1.7-64b 11/09/2015 12:38 (sjfnl124) $

Command line: /opt/IC617/tools.lnx86/dfII/bin/64bit/LVS -dir /home/work/LVS -l -s -t /home/work/LVS/layout /home/work/LVS/schematic

 GENERIC PDK LVS Rules

Devices in the netlist but not in the rules:
        g45n1svt

The net-lists failed to match.

                             layout  schematic
                                instances
        un-matched              36      7
        rewired                 2       0
        size errors             2       2
        pruned                  0       0
        active                  38      9
        total                   38      9

                                  nets
        un-matched              3       3
        merged                  0       0
        pruned                  0       0
        active                  12      12
        total                   12      12

Probe files from /home/work/LVS/schematic

devbad.out:
I /NM3
? Device does not cross-match.

audit.out:
I /R1
? L Value mismatch : l = 8e-06 (layout) vs 4e-06 (schematic)
"""

SAMPLE_LVS_MATCH = """@(#)$CDS: LVS version 6.1.7-64b 11/09/2015 12:38 (sjfnl124) $
The net-lists match.
"""

SAMPLE_LVS_FATAL = """@(#)$CDS: LVS version 6.1.7-64b 11/09/2015 12:38 (sjfnl124) $
*****  LVS terminated abnormally  *****
"""


def test_lvs_monitor_parses_mismatch_report():
    processor = DummyProcessor()
    monitor = LVSMonitor(processor)

    result = monitor.parse_report(SAMPLE_LVS_MISMATCH)

    assert result["status"] == "mismatch"
    assert "g45n1svt" in result["missing_rule_devices"]
    assert result["summary"]["unmatched_instances_layout"] == 36
    assert result["summary"]["unmatched_instances_schematic"] == 7
    assert result["summary"]["unmatched_nets_layout"] == 3
    assert result["summary"]["size_errors_layout"] == 2
    assert len(result["probe_diagnostics"]) == 2

    assert len(processor.events) == 1
    ev = processor.events[0]
    assert ev.source == EventSource.LVS
    assert ev.severity == EventSeverity.ERROR
    assert ev.event_type == "lvs_mismatch"
    assert "g45n1svt" in ev.message


def test_lvs_monitor_parses_clean_match():
    processor = DummyProcessor()
    monitor = LVSMonitor(processor)

    result = monitor.parse_report(SAMPLE_LVS_MATCH)

    assert result["status"] == "matched"
    assert len(processor.events) == 1
    assert processor.events[0].severity == EventSeverity.INFO
    assert processor.events[0].event_type == "lvs_clean"


def test_lvs_monitor_parses_fatal_termination():
    processor = DummyProcessor()
    monitor = LVSMonitor(processor)

    result = monitor.parse_report(SAMPLE_LVS_FATAL)

    assert result["status"] == "fatal"
    assert len(processor.events) == 1
    assert processor.events[0].severity == EventSeverity.FATAL
    assert processor.events[0].event_type == "lvs_tool_error"


@patch("backend.monitors.lvs_monitor.subprocess.run")
def test_lvs_check_once_deduplicates_identical_reports(mock_run):
    processor = DummyProcessor()
    monitor = LVSMonitor(processor)

    mock_run.return_value = MagicMock(returncode=0, stdout=SAMPLE_LVS_MISMATCH)

    first = monitor.check_once()
    second = monitor.check_once()

    assert first is not None
    assert second is None
    assert len(processor.events) == 1
