
import re
from pydantic import BaseModel

from backend.core.events import CadenceEvent
from backend.storage.database import get_enabled_error_rules


class AnalysisResult(BaseModel):
    """Structured output from the rule-based analyzer."""

    event_id: str
    category: str
    detected_issue: str
    probable_cause: str
    recommended_investigation: str
    confidence: str
    requires_ai: bool


class RuleBasedAnalyzer:
    """Classifies Cadence errors using rules stored in SQLite."""

    def analyze(self, event: CadenceEvent) -> AnalysisResult:

        message = (
            f"{event.event_type} "
            f"{event.message} "
            f"{event.raw_message or ''}"
        )

        # Fetch active rules from the database.
        rules = get_enabled_error_rules()

        for rule in rules:
            if re.search(rule["pattern"], message, re.IGNORECASE):

                return AnalysisResult(
                    event_id=event.event_id,
                    category=rule["category"],
                    detected_issue=rule["detected_issue"],
                    probable_cause=rule["probable_cause"],
                    recommended_investigation=rule[
                        "recommended_investigation"
                    ],
                    confidence="high",
                    requires_ai=False,
                )

        # Unknown errors are candidates for AI diagnosis.
        return AnalysisResult(
            event_id=event.event_id,
            category="unclassified",
            detected_issue="unknown_issue",
            probable_cause="No matching predefined rule was found.",
            recommended_investigation=(
                "Collect additional logs and design context."
            ),
            confidence="low",
            requires_ai=event.severity in ("error", "fatal"),
        )
