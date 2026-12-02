
from backend.core.events import CadenceEvent, EventSource, EventSeverity
from backend.analyzers.rule_analyzer import RuleBasedAnalyzer


def test_known_error_is_classified_without_ai():
    analyzer = RuleBasedAnalyzer()

    event = CadenceEvent(
        source=EventSource.CIW,
        severity=EventSeverity.ERROR,
        event_type="skill_error",
        message="Undefined function encountered"
    )

    result = analyzer.analyze(event)

    assert result.detected_issue == "undefined_function"
    assert result.requires_ai is False


def test_unknown_error_requires_ai():
    analyzer = RuleBasedAnalyzer()

    event = CadenceEvent(
        source=EventSource.CIW,
        severity=EventSeverity.ERROR,
        event_type="unknown_error",
        message="Unexpected database operation failure"
    )

    result = analyzer.analyze(event)

    assert result.detected_issue == "unknown_issue"
    assert result.requires_ai is True
