
from unittest.mock import patch

from backend.diagnostics.agy_bridge import AGYBridge
from backend.diagnostics.response_parser import parse_agy_response


def test_agy_pipeline_response_parsing():
    mock_agy_response = {
        "status": "SUCCESS",
        "response": """
        {
            "category": "skill_error",
            "detected_issue": "Invalid cellView",
            "probable_cause": "The requested cellView may not exist.",
            "recommended_investigation": "Verify library, cell and view names.",
            "confidence": "high",
            "missing_information": [],
            "suggested_rule": {
                "description": "Invalid cellView error",
                "validated": true
            }
        }
        """,
    }

    bridge = AGYBridge()

    with patch.object(
        bridge,
        "diagnose",
        return_value=mock_agy_response,
    ) as mock_diagnose:

        response = bridge.diagnose("Simulated diagnostic prompt")

        assert response["status"] == "SUCCESS"

        diagnosis = parse_agy_response(response["response"])

        assert diagnosis.category == "skill_error"
        assert diagnosis.detected_issue == "Invalid cellView"
        assert diagnosis.confidence == "high"

        # AGY suggestions must never become validated automatically.
        assert diagnosis.suggested_rule["validated"] is False

        mock_diagnose.assert_called_once_with(
            "Simulated diagnostic prompt"
        )
