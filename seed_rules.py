
from backend.storage.database import seed_error_rules
from backend.analyzers.rule_analyzer import RuleBasedAnalyzer

# Load the existing predefined rules.
rules = RuleBasedAnalyzer.RULES

# Store them in SQLite.
seed_error_rules(rules)

print(f"Total predefined rules processed: {len(rules)}")
