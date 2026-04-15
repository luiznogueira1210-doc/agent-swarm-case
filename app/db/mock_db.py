"""
app/db/mock_db.py
In-memory SQLite database seeded with fake accounts and transactions.
Initialized on first import. Use get_connection() to access the shared connection.
"""
import sqlite3
import logging

logger = logging.getLogger(__name__)

_conn: sqlite3.Connection = None


def get_connection() -> sqlite3.Connection:
    """Return the module-level singleton SQLite connection, creating it if needed."""
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(":memory:", check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _create_schema(_conn)
        seed_db(_conn)
        logger.info("mock_db: in-memory SQLite initialized and seeded")
    return _conn


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS accounts (
            user_id TEXT PRIMARY KEY,
            name    TEXT,
            plan    TEXT,
            status  TEXT,
            balance REAL
        );
        CREATE TABLE IF NOT EXISTS transactions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT,
            amount      REAL,
            type        TEXT,
            description TEXT,
            date        TEXT
        );
    """)
    conn.commit()


def seed_db(conn: sqlite3.Connection) -> None:
    """Insert deterministic seed data. Safe to call multiple times (uses INSERT OR IGNORE)."""
    accounts = [
        ("user_001", "Alice Souza",  "pro",   "active",    1500.00),
        ("user_002", "Bruno Lima",   "basic", "active",     320.50),
        ("user_003", "Carla Mendes", "pro",   "suspended",    0.00),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO accounts (user_id, name, plan, status, balance) VALUES (?,?,?,?,?)",
        accounts,
    )

    transactions = [
        # user_001 — 5 transactions
        ("user_001", 200.00, "credit", "Venda online",        "2024-03-01"),
        ("user_001", -50.00, "debit",  "Taxa mensal",         "2024-03-05"),
        ("user_001", 800.00, "credit", "Transferência PIX",   "2024-03-10"),
        ("user_001", -30.00, "debit",  "Estorno parcial",     "2024-03-12"),
        ("user_001", 150.00, "credit", "Venda maquininha",    "2024-03-15"),
        # user_002 — 5 transactions
        ("user_002",  75.00, "credit", "Venda link",          "2024-03-02"),
        ("user_002", -10.00, "debit",  "Taxa transação",      "2024-03-04"),
        ("user_002", 120.00, "credit", "Venda maquininha",    "2024-03-08"),
        ("user_002", -20.00, "debit",  "Taxa mensal",         "2024-03-11"),
        ("user_002",  60.00, "credit", "Transferência PIX",   "2024-03-14"),
        # user_003 — 5 transactions
        ("user_003", 500.00, "credit", "Venda online",        "2024-02-20"),
        ("user_003",-500.00, "debit",  "Estorno total",       "2024-02-22"),
        ("user_003",  90.00, "credit", "Venda link",          "2024-02-25"),
        ("user_003", -90.00, "debit",  "Chargebacks",         "2024-02-26"),
        ("user_003",   0.00, "debit",  "Conta suspensa",      "2024-03-01"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO transactions (user_id, amount, type, description, date) VALUES (?,?,?,?,?)",
        transactions,
    )
    conn.commit()
