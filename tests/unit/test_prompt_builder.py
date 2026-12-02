
from backend.core.events import CadenceEvent, EventSource, EventSeverity
from backend.diagnostics.prompt_builder import build_diagnostic_prompt


def test_diagnostic_prompt_contains_required_instructions():
    event = CadenceEvent(
        source=EventSource.CIW,
        severity=EventSeverity.ERROR,
        event_type="skill_error",
        message="dbOpenCellViewByType failed to open cellView"
    )

    prompt = build_diagnostic_prompt(event)

    assert "RULE SUGGESTION INSTRUCTIONS" in prompt
    assert '"pattern"' in prompt
    assert '"validated": false' in prompt
    assert '"suggested_rule": null' in prompt
    assert "Do not invent missing information" in prompt
