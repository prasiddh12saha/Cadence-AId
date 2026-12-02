
import json
from pydantic import BaseModel, Field, ValidationError


class AGYDiagnosis(BaseModel):
    """Validated structure for an AGY-generated diagnosis."""

    category: str
    detected_issue: str
    probable_cause: str
    recommended_investigation: str
    confidence: str
    missing_information: list[str] = Field(default_factory=list)
    suggested_rule: dict | None = None


def parse_agy_response(response: str) -> AGYDiagnosis:
    """Extract and validate the JSON diagnosis returned by AGY."""

    try:
        # Locate the JSON object in the response.
        start = response.find("{")
        end = response.rfind("}")

        if start == -1 or end == -1 or end < start:
            raise ValueError("No JSON object found in AGY response.")

        json_text = response[start:end + 1]

        data = json.loads(json_text)

        diagnosis = AGYDiagnosis.model_validate(data)

        # Validate confidence.
        if diagnosis.confidence.lower() not in (
            "high", "medium", "low"
        ):
            raise ValueError(
                f"Invalid confidence value: {diagnosis.confidence}"
            )

        # AI-generated rules must never be trusted automatically.
        if diagnosis.suggested_rule is not None:
            diagnosis.suggested_rule["validated"] = False

        return diagnosis

    except (json.JSONDecodeError, ValidationError) as error:
        raise ValueError(
            "AGY returned an invalid diagnostic structure."
        ) from error
