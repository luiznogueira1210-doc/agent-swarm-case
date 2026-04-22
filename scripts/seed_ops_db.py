"""
scripts/seed_ops_db.py — Populate ops.db with realistic demo interaction data.
"""
import sqlite3
import random
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "ops.db"

# Timestamp helpers: offsets in hours from now
def ts(hours_ago: float) -> str:
    return f"datetime('now', '-{hours_ago} hours')"

# Fixed seed for reproducibility
random.seed(42)

INTERACTIONS = []

# ── human_redirect (8) ─────────────────────────────────────────────────────
# At least 4 within last 48 hours
hr_summaries = [
    "User requested human agent after account suspension inquiry",
    "User expressed frustration about transfer failure",
    "High risk account triggered automatic escalation",
    "User asked to cancel account, expressed dissatisfaction",
    "Repeated failed login attempts, user escalated",
    "User reported unauthorized transaction",
    "User demanded refund after disputed charge",
    "User escalated after third unanswered PIX inquiry",
]
hr_entries = [
    # 4 within last 48h — 3 HIGH + 1 MEDIUM
    ("user_003", "human_redirect", "escalation", hr_summaries[0], "HIGH",   6),
    ("user_003", "human_redirect", "escalation", hr_summaries[2], "HIGH",  18),
    ("user_001", "human_redirect", "escalation", hr_summaries[4], "MEDIUM", 30),
    ("user_002", "human_redirect", "escalation", hr_summaries[6], "HIGH",  42),
    # 4 older — 2 MEDIUM
    ("user_004", "human_redirect", "escalation", hr_summaries[1], "MEDIUM", 72),
    ("user_005", "human_redirect", "escalation", hr_summaries[3], "MEDIUM", 120),
    ("user_001", "human_redirect", "escalation", hr_summaries[7], "MEDIUM", 144),
    ("user_003", "human_redirect", "escalation", hr_summaries[5], "MEDIUM", 160),
]
for user, agent, itype, summary, risk, h in hr_entries:
    INTERACTIONS.append((user, agent, itype, summary, None, risk, h))

# ── custom / scope_refusal (7) ──────────────────────────────────────────────
# At least 3 summaries repeated 2+ times
cr_summaries = [
    "User asked about competitor pricing",
    "User requested Palmeiras match results",
    "User asked general tax declaration question",
    "User asked about international transfers",
    "User requested cryptocurrency exchange information",
    "User asked about investment outside InfinitePay products",
]
# Repeat 3 of them so they show as patterns
cr_entries_raw = [
    cr_summaries[0],  # repeated below
    cr_summaries[1],  # repeated below
    cr_summaries[2],  # repeated below
    cr_summaries[0],  # 2nd occurrence
    cr_summaries[1],  # 2nd occurrence
    cr_summaries[2],  # 2nd occurrence
    cr_summaries[3],
]
cr_hours = [8, 24, 36, 52, 80, 110, 160]
cr_users = ["user_002", "user_004", "user_005", "user_001", "user_003", "user_002", "user_005"]
# custom gets LOW risk (7 entries → 7 LOW, bringing total LOW to 35)
for user, summary, h in zip(cr_users, cr_entries_raw, cr_hours):
    INTERACTIONS.append((user, "custom", "scope_refusal", summary, None, "LOW", h))

# ── customer_support (25) ───────────────────────────────────────────────────
cs_data = [
    # (user, itype, summary_snippet, risk, hours_ago)
    # 8 LOW, 10 MEDIUM, 7 HIGH = 25
    ("user_001", "account_inquiry",     "User asked about account balance",                  "LOW",     2),
    ("user_002", "account_inquiry",     "User requested account statement",                  "MEDIUM",  4),
    ("user_003", "account_inquiry",     "User inquired about account limits",                "HIGH",    5),
    ("user_004", "account_inquiry",     "User asked about fee structure",                    "LOW",     7),
    ("user_005", "account_inquiry",     "User requested account details update",             "MEDIUM",  9),
    ("user_001", "account_inquiry",     "User asked about account verification status",      "LOW",    14),
    ("user_002", "account_inquiry",     "User queried pending account review",               "MEDIUM", 20),
    ("user_003", "account_inquiry",     "User reported account access issue",                "HIGH",   26),
    ("user_004", "account_inquiry",     "User asked about account upgrade options",          "MEDIUM", 33),
    ("user_005", "account_inquiry",     "User inquired about account closure process",       "HIGH",   40),
    ("user_001", "transaction_inquiry", "User asked about PIX transfer status",              "LOW",    11),
    ("user_002", "transaction_inquiry", "User reported failed TED transfer",                 "MEDIUM", 22),
    ("user_003", "transaction_inquiry", "User queried suspicious transaction",               "HIGH",   28),
    ("user_004", "transaction_inquiry", "User asked about transaction fee",                  "MEDIUM", 45),
    ("user_005", "transaction_inquiry", "User requested transaction history",                "LOW",    55),
    ("user_001", "transaction_inquiry", "User inquired about international transfer limit",  "MEDIUM", 65),
    ("user_002", "transaction_inquiry", "User asked about chargeback process",               "HIGH",   78),
    ("user_003", "transaction_inquiry", "User reported duplicate charge",                    "HIGH",   88),
    ("user_001", "general_question",    "User asked about InfinitePay card benefits",        "LOW",     3),
    ("user_002", "general_question",    "User asked about merchant fee rates",               "MEDIUM", 13),
    ("user_004", "general_question",    "User asked about payment link expiry",              "LOW",    19),
    ("user_005", "general_question",    "User asked about InfinitePay app features",         "MEDIUM", 29),
    ("user_001", "general_question",    "User asked about QR code payments",                 "HIGH",   38),
    ("user_002", "general_question",    "User asked about split payment options",            "LOW",    48),
    ("user_004", "general_question",    "User asked about automatic billing setup",          "MEDIUM", 60),
]
for user, itype, summary, risk, h in cs_data:
    INTERACTIONS.append((user, "customer_support", itype, summary, None, risk, h))

# ── knowledge (20) ──────────────────────────────────────────────────────────
kn_data = [
    ("user_001", "general_question", "Explained InfinitePay card cancellation policy",    1),
    ("user_002", "general_question", "Explained PIX transfer limits and schedules",       3),
    ("user_003", "general_question", "Explained how to generate payment links",           6),
    ("user_004", "general_question", "Explained InfinitePay fee structure for merchants", 10),
    ("user_005", "general_question", "Explained how to dispute a transaction",            15),
    ("user_001", "general_question", "Explained contactless payment setup",               21),
    ("user_002", "general_question", "Explained InfinitePay account tiers",               27),
    ("user_003", "general_question", "Explained how to add a secondary user",             32),
    ("user_004", "general_question", "Explained InfinitePay cashback program",            37),
    ("user_005", "general_question", "Explained auto-debit configuration",                44),
    ("user_001", "general_question", "Explained how to freeze InfinitePay card",          50),
    ("user_002", "general_question", "Explained transaction notification settings",       58),
    ("user_003", "general_question", "Explained InfinitePay business account features",   66),
    ("user_004", "general_question", "Explained withdrawal limits and schedules",         74),
    ("user_005", "general_question", "Explained how to update account address",           82),
    ("user_001", "account_inquiry",  "Provided info on account statement format",         90),
    ("user_002", "account_inquiry",  "Provided info on InfinitePay card replacement",    100),
    ("user_003", "account_inquiry",  "Provided info on joint account options",            112),
    ("user_004", "account_inquiry",  "Provided info on InfinitePay insurance products",  130),
    ("user_005", "account_inquiry",  "Provided info on digital account opening process", 155),
]
kn_risks = ["LOW"] * 20
for (user, itype, summary, h), risk in zip(kn_data, kn_risks):
    INTERACTIONS.append((user, "knowledge", itype, summary, None, risk, h))

# ── Build SQL ────────────────────────────────────────────────────────────────
INSERT = """
INSERT INTO interaction_logs (timestamp, user_id, agent_used, interaction_type, summary, patterns, risk_level)
VALUES ({ts}, '{user}', '{agent}', '{itype}', '{summary}', {patterns}, {risk});
"""

statements = []
for (user, agent, itype, summary, patterns, risk, hours) in INTERACTIONS:
    summary_escaped = summary.replace("'", "''")
    risk_val = f"'{risk}'" if risk else "NULL"
    pat_val  = f"'{patterns}'" if patterns else "NULL"
    statements.append(
        f"INSERT INTO interaction_logs (timestamp, user_id, agent_used, interaction_type, summary, patterns, risk_level) "
        f"VALUES (datetime('now', '-{hours} hours'), '{user}', '{agent}', '{itype}', '{summary_escaped}', {pat_val}, {risk_val});"
    )

conn = sqlite3.connect(DB_PATH)
conn.execute("DELETE FROM interaction_logs;")
conn.execute("DELETE FROM sqlite_sequence WHERE name='interaction_logs';")
for stmt in statements:
    conn.execute(stmt)
conn.commit()

total = conn.execute("SELECT COUNT(*) FROM interaction_logs").fetchone()[0]
by_agent = conn.execute(
    "SELECT agent_used, COUNT(*) FROM interaction_logs GROUP BY agent_used ORDER BY COUNT(*) DESC"
).fetchall()
by_risk = conn.execute(
    "SELECT risk_level, COUNT(*) FROM interaction_logs GROUP BY risk_level ORDER BY COUNT(*) DESC"
).fetchall()
conn.close()

print(f"Seeded {total} interactions")
print("By agent:", by_agent)
print("By risk: ", by_risk)
