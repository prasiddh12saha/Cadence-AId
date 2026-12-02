
from backend.diagnostics.agy_bridge import AGYBridge

bridge = AGYBridge(timeout=300)

print("Testing Python-to-AGY communication...\n")

result = bridge.diagnose(
    "Reply with exactly: PYTHON_AGY_CONNECTION_SUCCESS"
)

print("AGY Status:", result["status"])
print("AGY Response:", result["response"])
print("Conversation ID:", result["conversation_id"])

assert result["status"] == "SUCCESS"
assert "PYTHON_AGY_CONNECTION_SUCCESS" in result["response"]

print("\nPython-to-AGY bridge test passed!")
