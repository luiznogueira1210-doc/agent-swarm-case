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
            user_id              TEXT PRIMARY KEY,
            name                 TEXT,
            plan                 TEXT,
            status               TEXT,
            balance              REAL,
            monthly_revenue_brl  REAL,
            suspension_reason    TEXT
        );
        CREATE TABLE IF NOT EXISTS transactions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     TEXT,
            amount      REAL,
            type        TEXT,
            description TEXT,
            date        TEXT
        );
        CREATE TABLE IF NOT EXISTS plan_rates (
            plan                   TEXT PRIMARY KEY,
            pix_rate               REAL,
            debit_rate             REAL,
            credit_1x_rate         REAL,
            credit_12x_rate        REAL,
            monthly_fee_brl        REAL,
            revenue_threshold_brl  REAL
        );
    """)
    conn.commit()


def seed_db(conn: sqlite3.Connection) -> None:
    """Insert deterministic seed data. Safe to call multiple times (uses INSERT OR IGNORE)."""
    accounts = [
        ("user_001", "Alice Souza",   "pro",     "active",    5000.00,  72000.0,  None),
        ("user_002", "João Martins",  "basic",   "active",    2000.00,  15000.0,  None),
        ("user_003", "Carla Mendes",  "pro",     "suspended",    0.00,  85000.0,
         "Identificamos movimentações atípicas na sua conta — débitos de alto valor em sequência e uma "
         "solicitação de estorno recente. Por segurança, suspendemos o acesso preventivamente enquanto "
         "nossa equipe de risco analisa."),
        ("user_004", "Pedro Costa",   "basic",   "active",    3200.00,   8000.0,  None),
        ("user_005", "Ana Lima",      "starter", "active",     800.00,   3000.0,  None),
        ("user_006", "Rafael Silva",  "premium", "active",   18000.00, 150000.0,  None),
        ("user_007", "Beatriz Rocha", "starter", "active",       0.00,      0.0,  None),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO accounts "
        "(user_id, name, plan, status, balance, monthly_revenue_brl, suspension_reason) "
        "VALUES (?,?,?,?,?,?,?)",
        accounts,
    )

    plan_rates = [
        ("starter", 0.0, 1.47, 3.19, 11.49, 0.0,    0.0),
        ("basic",   0.0, 1.09, 2.99, 10.49, 0.0, 10000.0),
        ("pro",     0.0, 0.89, 2.79,  9.49, 0.0, 50000.0),
        ("premium", 0.0, 0.75, 2.69,  8.99, 0.0,100000.0),
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO plan_rates "
        "(plan, pix_rate, debit_rate, credit_1x_rate, credit_12x_rate, monthly_fee_brl, revenue_threshold_brl) "
        "VALUES (?,?,?,?,?,?,?)",
        plan_rates,
    )

    transactions = [
        # user_001 — Alice Souza, boutique owner (pro)
        ("user_001",  1240.00, "credit_1x",  "Venda — Loja Bella Moda",          "2026-03-01"),
        ("user_001",   380.00, "pix",         "Venda — Loja Bella Moda",          "2026-03-05"),
        ("user_001",  -150.00, "debit",       "Taxa mensal — InfinitePay",        "2026-03-10"),
        ("user_001",  2100.00, "credit_12x", "Venda parcelada — Loja Bella Moda", "2026-03-18"),
        ("user_001",   560.00, "pix",         "Venda — Loja Bella Moda",          "2026-03-22"),
        ("user_001",   -89.00, "debit",       "Antecipação de recebíveis",        "2026-03-28"),
        # user_002 — João Martins, small food business (basic)
        ("user_002",   450.00, "pix",        "Venda — Sabor Caseiro Restaurante", "2026-03-03"),
        ("user_002",   310.00, "credit_1x",  "Venda — Sabor Caseiro Restaurante", "2026-03-07"),
        ("user_002",  -150.00, "debit",      "Taxa mensal — InfinitePay",         "2026-03-12"),
        ("user_002",   290.00, "pix",        "Venda — Sabor Caseiro Restaurante", "2026-03-19"),
        ("user_002",   175.00, "credit_1x",  "Venda — Sabor Caseiro Restaurante", "2026-03-25"),
        ("user_002",   530.00, "pix",        "Venda fim de semana — Sabor Caseiro","2026-03-30"),
        # user_003 — Carla Mendes, suspended, HIGH risk signals
        ("user_003", 12000.00, "credit_1x", "Venda — Carla Mendes ME",            "2026-03-01"),
        ("user_003", -9800.00, "debit",     "Transferência saída",                "2026-03-04"),
        ("user_003",  8500.00, "credit_1x", "Venda — Carla Mendes ME",            "2026-03-06"),
        ("user_003", -8500.00, "debit",     "Transferência saída",                "2026-03-07"),
        ("user_003", -3200.00, "debit",     "Estorno solicitado — contestação",   "2026-03-08"),
        ("user_003",   500.00, "pix",       "Venda — Carla Mendes ME",            "2026-03-09"),
        # user_004 — Pedro Costa, auto parts shop, chargebacks (basic)
        ("user_004",   780.00, "credit_1x",  "Venda — AutoPeças Costa",           "2026-03-02"),
        ("user_004",  -420.00, "debit",      "Estorno — chargeback cliente",      "2026-03-08"),
        ("user_004",  1100.00, "credit_1x",  "Venda — AutoPeças Costa",           "2026-03-14"),
        ("user_004",  -380.00, "debit",      "Estorno — chargeback cliente",      "2026-03-20"),
        ("user_004",   650.00, "pix",        "Venda — AutoPeças Costa",           "2026-03-24"),
        ("user_004",   920.00, "credit_12x", "Venda parcelada — AutoPeças Costa", "2026-03-29"),
        # user_005 — Ana Lima, freelance designer, high frequency pix (starter)
        ("user_005",   200.00, "pix", "Pagamento projeto — cliente Marcos",   "2026-03-15"),
        ("user_005",   150.00, "pix", "Pagamento projeto — cliente Sofia",    "2026-03-15"),
        ("user_005",   180.00, "pix", "Pagamento projeto — cliente Renata",   "2026-03-15"),
        ("user_005",   220.00, "pix", "Pagamento projeto — cliente Bruno",    "2026-03-15"),
        ("user_005",   160.00, "pix", "Pagamento projeto — cliente Juliana",  "2026-03-16"),
        ("user_005",   190.00, "pix", "Pagamento projeto — cliente Thiago",   "2026-03-16"),
        ("user_005",   175.00, "pix", "Pagamento projeto — cliente Camila",   "2026-03-16"),
        ("user_005",   140.00, "pix", "Pagamento projeto — cliente Eduardo",  "2026-03-16"),
        # user_006 — Rafael Silva, premium, high-volume electronics store
        ("user_006",  8400.00, "credit_12x", "Venda parcelada — TechStore Rafael", "2026-03-05"),
        ("user_006",  3200.00, "credit_1x",  "Venda — TechStore Rafael",           "2026-03-10"),
        ("user_006", 12000.00, "credit_12x", "Venda parcelada — TechStore Rafael", "2026-03-14"),
        ("user_006",  5600.00, "credit_1x",  "Venda — TechStore Rafael",           "2026-03-19"),
        ("user_006",  9800.00, "credit_12x", "Venda parcelada — TechStore Rafael", "2026-03-24"),
        ("user_006",  -450.00, "debit",      "Taxa antecipação de recebíveis",     "2026-03-28"),
        # user_007 — Beatriz Rocha, no transactions yet (starter, prospect)
    ]
    conn.executemany(
        "INSERT OR IGNORE INTO transactions (user_id, amount, type, description, date) VALUES (?,?,?,?,?)",
        transactions,
    )
    conn.commit()


def get_account_status(user_id: str) -> dict:
    conn = get_connection()
    row = conn.execute(
        "SELECT user_id, name, plan, balance, status, monthly_revenue_brl, suspension_reason "
        "FROM accounts WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if row is None:
        return {}
    return {
        "user_id": row["user_id"],
        "name": row["name"],
        "plan": row["plan"],
        "balance": row["balance"],
        "status": row["status"],
        "monthly_revenue_brl": row["monthly_revenue_brl"],
        "suspension_reason": row["suspension_reason"],
    }


def get_transaction_history(user_id: str, limit: int = 20) -> list[dict]:
    conn = get_connection()
    rows = conn.execute(
        "SELECT date, amount, type, description FROM transactions "
        "WHERE user_id = ? ORDER BY date DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return [
        {
            "date": row["date"],
            "amount": row["amount"],
            "type": row["type"],
            "description": row["description"],
        }
        for row in rows
    ]


def get_plan_rates(plan: str) -> dict:
    conn = get_connection()
    row = conn.execute(
        "SELECT plan, pix_rate, debit_rate, credit_1x_rate, credit_12x_rate, "
        "monthly_fee_brl, revenue_threshold_brl FROM plan_rates WHERE plan = ?",
        (plan,),
    ).fetchone()
    if row is None:
        return {}
    return {
        "plan": row["plan"],
        "pix_rate": row["pix_rate"],
        "debit_rate": row["debit_rate"],
        "credit_1x_rate": row["credit_1x_rate"],
        "credit_12x_rate": row["credit_12x_rate"],
        "monthly_fee_brl": row["monthly_fee_brl"],
        "revenue_threshold_brl": row["revenue_threshold_brl"],
    }
