"""
app/db/ops_db.py
Persistent SQLite database for Operations Intelligence logs.
Initialized on first import. Use get_ops_connection() to access the shared connection.
"""
import json
import logging
import sqlite3
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

_conn: sqlite3.Connection = None


def get_ops_connection() -> sqlite3.Connection:
    """Return the module-level singleton SQLite connection to ops.db, creating it if needed."""
    global _conn
    if _conn is None:
        _conn = sqlite3.connect("ops.db", check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _create_schema(_conn)
        logger.info("ops_db: persistent SQLite (ops.db) initialized")
    return _conn


def _create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS interaction_logs (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp        TEXT,
            user_id          TEXT,
            agent_used       TEXT,
            interaction_type TEXT,
            summary          TEXT,
            patterns         TEXT,
            risk_level       TEXT
        );
    """)
    conn.commit()


def log_interaction(
    *,
    user_id: str,
    agent_used: str,
    interaction_type: str,
    summary: str,
    patterns: list,
    risk_level,
) -> None:
    """Insert one row into interaction_logs. patterns list is JSON-serialised."""
    conn = get_ops_connection()
    conn.execute(
        """
        INSERT INTO interaction_logs
            (timestamp, user_id, agent_used, interaction_type, summary, patterns, risk_level)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            datetime.now(timezone.utc).isoformat(),
            user_id,
            agent_used,
            interaction_type,
            summary,
            json.dumps(patterns),
            risk_level,
        ),
    )
    conn.commit()
    logger.info("ops_db: logged interaction user=%s agent=%s type=%s", user_id, agent_used, interaction_type)
