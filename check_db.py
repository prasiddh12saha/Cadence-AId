
import sqlite3
from backend.storage.database import DB_PATH

con = sqlite3.connect(DB_PATH)

print("\nStored Error Rules:\n")

rows = con.execute("""
    SELECT detected_issue, origin, validation_status, is_enabled
    FROM error_rules
    ORDER BY detected_issue
""").fetchall()

for row in rows:
    print(
        f"Issue: {row[0]} | "
        f"Origin: {row[1]} | "
        f"Status: {row[2]} | "
        f"Enabled: {row[3]}"
    )

print(f"\nTotal rules: {len(rows)}")

con.close()
