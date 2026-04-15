"""
app/api/ops.py
Operations insights endpoint — aggregates interaction_logs from ops.db.
"""
import logging

from fastapi import APIRouter

from app.db.ops_db import get_ops_connection

logger = logging.getLogger(__name__)
ops_router = APIRouter()


@ops_router.get("/insights")
async def get_insights() -> dict:
    """
    Return aggregated interaction counts from ops.db.

    Response shape:
    {
        "total_interactions": 12,
        "by_agent": {"customer_support": 5, "knowledge": 4, "human_redirect": 2, "custom": 1},
        "by_interaction_type": {"account_inquiry": 3, "transaction_inquiry": 2, ...}
    }
    """
    conn = get_ops_connection()

    total_row = conn.execute("SELECT COUNT(*) AS cnt FROM interaction_logs").fetchone()
    total = total_row["cnt"] if total_row else 0

    by_agent_rows = conn.execute(
        "SELECT agent_used, COUNT(*) AS cnt FROM interaction_logs GROUP BY agent_used"
    ).fetchall()
    by_agent = {row["agent_used"]: row["cnt"] for row in by_agent_rows}

    by_type_rows = conn.execute(
        "SELECT interaction_type, COUNT(*) AS cnt FROM interaction_logs GROUP BY interaction_type"
    ).fetchall()
    by_interaction_type = {row["interaction_type"]: row["cnt"] for row in by_type_rows}

    return {
        "total_interactions": total,
        "by_agent": by_agent,
        "by_interaction_type": by_interaction_type,
    }
