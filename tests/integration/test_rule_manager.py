
import pytest

from backend.analyzers.rule_manager import RuleManager
from backend.storage.database import initialize_database


def test_rule_manager_lifecycle(tmp_path):
    db_path = tmp_path / "test_cadenceai.db"
    initialize_database(db_path)

    manager = RuleManager(db_path=db_path)

    suggestion = {
        "pattern": r"dbOpenCellViewByType.*invalid cellView",
        "category": "skill_error",
        "detected_issue": "Invalid cellView",
        "probable_cause": "The requested cellView may not exist.",
        "recommended_investigation": "Verify library, cell and view names.",
    }

    # TEST 1: Insert a new AI-generated rule.
    result = manager.add_suggested_rule(suggestion)

    assert result["status"] == "pending"
    rule_id = result["rule_id"]

    # TEST 2: Verify pending rule is disabled.
    pending_rules = manager.get_pending_rules()

    rule = next(
        item for item in pending_rules
        if item["rule_id"] == rule_id
    )

    assert rule["validation_status"] == "pending"
    assert rule["is_enabled"] == 0
    assert rule["origin"] == "agy"

    # TEST 3: Duplicate detection.
    duplicate = manager.add_suggested_rule(suggestion)

    assert duplicate["status"] == "duplicate"
    assert duplicate["rule_id"] == rule_id

    # TEST 4: Manual validation.
    validated = manager.review_rule(rule_id, "validate")

    assert validated["validation_status"] == "validated"
    assert validated["is_enabled"] is True

    # TEST 5: Invalid regex protection.
    invalid_suggestion = suggestion.copy()
    invalid_suggestion["pattern"] = "["

    with pytest.raises(ValueError):
        manager.add_suggested_rule(invalid_suggestion)

    # TEST 6: Incomplete rule protection.
    incomplete_suggestion = {
        "description": "Incomplete AI suggestion"
    }

    with pytest.raises(ValueError):
        manager.add_suggested_rule(incomplete_suggestion)

    # TEST 7: Prevent repeated review.
    with pytest.raises(ValueError):
        manager.review_rule(rule_id, "reject")

    # TEST 8: Rejection workflow.
    rejection_suggestion = {
        "pattern": r"rejectedTestPattern.*failed",
        "category": "test_error",
        "detected_issue": "Test rejection issue",
        "probable_cause": "Test cause",
        "recommended_investigation": "Test investigation",
    }

    rejection_result = manager.add_suggested_rule(
        rejection_suggestion
    )

    assert rejection_result["status"] == "pending"

    rejection_review = manager.review_rule(
        rejection_result["rule_id"],
        "reject",
    )

    assert rejection_review["validation_status"] == "rejected"
    assert rejection_review["is_enabled"] is False

    pending_rules = manager.get_pending_rules()

    assert all(
        item["rule_id"] != rejection_result["rule_id"]
        for item in pending_rules
    )
