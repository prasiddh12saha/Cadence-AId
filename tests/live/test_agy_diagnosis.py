
from backend.core.events import (
    CadenceEvent,
    EventSource,
    EventSeverity
)

from backend.diagnostics.prompt_builder import build_diagnostic_prompt
from backend.diagnostics.agy_bridge import AGYBridge


# Simulate an unfamiliar Cadence error.
event = CadenceEvent(
    source=EventSource.CIW,
    severity=EventSeverity.ERROR,
    event_type="skill_error",
    message="Unexpected database operation failure",
    raw_message=(
        "*Error* dbOpenCellViewByType: "
        "invalid cellView"
    )
)

# Supply additional diagnostic evidence.
evidence = {
    "operation": "Opening schematic",
    "library": "gpdk045",
    "recent_log_lines": [
        "Loading library gpdk045",
        "*Error* dbOpenCellViewByType: invalid cellView"
    ]
}

# Construct the diagnostic prompt.
prompt = build_diagnostic_prompt(event, evidence)

# Send the prompt to AGY.
bridge = AGYBridge(timeout=300)
result = bridge.diagnose(prompt)

print("\nAGY Execution Status:", result["status"])
print("Conversation ID:", result["conversation_id"])

print("\nAGY Diagnostic Response:\n")
print(result["response"])

assert result["status"] == "SUCCESS"
assert result["response"].strip()

print("\nLive AGY diagnostic test passed!")
