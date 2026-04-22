"""
app/api/ops.py
Operations insights endpoint — aggregates interaction_logs from ops.db.
"""
import logging

from fastapi import APIRouter, Depends

from app.core.auth_middleware import require_auth
from app.db.ops_db import get_ops_connection

logger = logging.getLogger(__name__)
ops_router = APIRouter()


_ZEROED_RESPONSE: dict = {
    "total_interactions": 0,
    "high_risk_count": 0,
    "human_escalations": 0,
    "custom_refusals": 0,
    "by_agent": {},
    "by_interaction_type": {},
    "recent_interactions": [],
}


@ops_router.get("/insights")
async def get_insights(_: str = Depends(require_auth)) -> dict:
    """
    Return aggregated interaction counts from ops.db.

    Response shape:
    {
        "total_interactions": 12,
        "high_risk_count": 3,
        "human_escalations": 2,
        "custom_refusals": 1,
        "by_agent": {"CUSTOMER_SUPPORT": 5, "KNOWLEDGE": 4},
        "by_interaction_type": {"account_inquiry": 3, "knowledge_query": 4},
        "recent_interactions": [{"id": 12, "timestamp": "...", "user_id": "...",
                                  "agent_used": "...", "interaction_type": "...",
                                  "risk_level": "HIGH"|"MEDIUM"|"LOW"|null, "summary": "..."}]
    }
    Returns zeroed response when ops.db has no records or on any query error.
    """
    try:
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

        high_risk_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM interaction_logs WHERE risk_level = 'HIGH'"
        ).fetchone()
        high_risk_count = high_risk_row["cnt"] if high_risk_row else 0

        human_esc_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM interaction_logs WHERE agent_used = 'ESCALATION'"
        ).fetchone()
        human_escalations = human_esc_row["cnt"] if human_esc_row else 0

        custom_refusal_row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM interaction_logs WHERE agent_used = 'CUSTOM'"
        ).fetchone()
        custom_refusals = custom_refusal_row["cnt"] if custom_refusal_row else 0

        recent_rows = conn.execute(
            """
            SELECT id, timestamp, user_id, agent_used, interaction_type, risk_level, summary
            FROM interaction_logs
            ORDER BY id DESC
            LIMIT 20
            """
        ).fetchall()
        recent_interactions = [
            {
                "id": row["id"],
                "timestamp": row["timestamp"],
                "user_id": row["user_id"],
                "agent_used": row["agent_used"],
                "interaction_type": row["interaction_type"],
                "risk_level": row["risk_level"],
                "summary": row["summary"],
            }
            for row in recent_rows
        ]

        return {
            "total_interactions": total,
            "high_risk_count": high_risk_count,
            "human_escalations": human_escalations,
            "custom_refusals": custom_refusals,
            "by_agent": by_agent,
            "by_interaction_type": by_interaction_type,
            "recent_interactions": recent_interactions,
        }
    except Exception as exc:
        logger.warning("get_insights query failed, returning zeroed response: %s", exc)
        return dict(_ZEROED_RESPONSE)
