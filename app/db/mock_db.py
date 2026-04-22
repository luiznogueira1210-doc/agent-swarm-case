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
        ("user_001", "Alice Souza",    "pro",   "active",       5000.00),
        ("user_002", "Bruno Lima",     "basic", "active",        120.00),
        ("user_003", "Carla Mendes",   "pro",   "suspended",       0.00),
        ("user_004", "Diego Ferreira", "basic", "active",        800.00),
        ("user_005", "Eva Rodrigues",  "pro",   "active",      25000.00),
        ("user_006", "Felipe Santos",  "basic", "active",          0.00),
        ("user_007", "Gisele Alves",   "pro",   "under_review",  3200.00),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO accounts (user_id, name, plan, status, balance) VALUES (?,?,?,?,?)",
        accounts,
    )

    transactions = [
        # user_001 — 5 normal credits/debits, last 30 days
        ("user_001",  200.00, "credit", "Venda online",        "2026-03-18"),
        ("user_001", -150.00, "debit",  "Taxa mensal",         "2026-03-20"),
        ("user_001", 1500.00, "credit", "Transferência PIX",   "2026-03-25"),
        ("user_001", -300.00, "debit",  "Pagamento fornecedor","2026-03-28"),
        ("user_001",  800.00, "credit", "Venda maquininha",    "2026-04-10"),
        # user_002 — 2 small credits + 1 debit
        ("user_002",   50.00, "credit", "Venda link",          "2026-03-15"),
        ("user_002",   80.00, "credit", "Venda maquininha",    "2026-03-20"),
        ("user_002",  -30.00, "debit",  "Taxa transação",      "2026-03-22"),
        # user_003 — 2 large debits within 24h + 1 estorno_total — triggers HIGH
        ("user_003", -48000.00, "debit",  "Saque suspeito A",     "2026-03-01"),
        ("user_003", -52000.00, "debit",  "Saque suspeito B",     "2026-03-01"),
        ("user_003",  48000.00, "credit", "Estorno total",         "2026-03-02"),
        # user_004 — 2 chargebacks + 1 normal credit — triggers MEDIUM
        ("user_004", -300.00, "chargeback", "Chargeback contestação", "2026-03-10"),
        ("user_004", -450.00, "chargeback", "Chargeback fraude",      "2026-03-15"),
        ("user_004",  600.00, "credit",     "Venda online",           "2026-03-20"),
        # user_005 — 8 transactions in 2 hours, all credits — high frequency
        ("user_005",  500.00, "credit", "Venda maquininha 1", "2026-04-01"),
        ("user_005",  750.00, "credit", "Venda maquininha 2", "2026-04-01"),
        ("user_005", 1200.00, "credit", "Venda maquininha 3", "2026-04-01"),
        ("user_005",  900.00, "credit", "Venda maquininha 4", "2026-04-01"),
        ("user_005", 2000.00, "credit", "Venda maquininha 5", "2026-04-01"),
        ("user_005",  650.00, "credit", "Venda maquininha 6", "2026-04-01"),
        ("user_005", 1100.00, "credit", "Venda maquininha 7", "2026-04-01"),
        ("user_005",  800.00, "credit", "Venda maquininha 8", "2026-04-01"),
        # user_006 — 1 debit that zeroed the balance
        ("user_006", -500.00, "debit", "Saque total conta", "2026-03-30"),
        # user_007 — 1 chargeback + 2 normal transactions
        ("user_007", -1200.00, "chargeback", "Chargeback cliente",  "2026-03-05"),
        ("user_007",  2000.00, "credit",     "Venda online",        "2026-03-10"),
        ("user_007",  -200.00, "debit",      "Taxa mensal",         "2026-03-15"),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO transactions (user_id, amount, type, description, date) VALUES (?,?,?,?,?)",
        transactions,
    )
    conn.commit()
