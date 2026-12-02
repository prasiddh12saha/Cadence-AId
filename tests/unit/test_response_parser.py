
import pytest

from backend.diagnostics.response_parser import parse_agy_response


VALID_RESPONSE = """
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
"""


def test_valid_agy_response():
    result = parse_agy_response(VALID_RESPONSE)

    assert result.category == "skill_error"
    assert result.confidence == "high"
    assert result.suggested_rule["validated"] is False


def test_invalid_json_is_rejected():
    with pytest.raises(ValueError):
        parse_agy_response('{"category": "skill_error", invalid}')


def test_invalid_confidence_is_rejected():
    invalid_response = """
    {
        "category": "skill_error",
        "detected_issue": "Invalid cellView",
        "probable_cause": "Unknown",
        "recommended_investigation": "Check the library.",
        "confidence": "certain",
        "missing_information": [],
        "suggested_rule": null
    }
    """

    with pytest.raises(ValueError):
        parse_agy_response(invalid_response)
