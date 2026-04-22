"""
app/api/ops.py
Operations insights endpoint — aggregates interaction_logs from ops.db.
"""
import logging
import time

from fastapi import APIRouter, Depends

from app.core.auth_middleware import require_auth
from app.db.ops_db import get_ops_connection

_briefing_cache: dict = {"data": None, "ts": 0}
CACHE_TTL = 300  # 5 minutes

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


_ZEROED_ANALYSIS: dict = {
    "top_failing_patterns": [],
    "risk_trend": [],
    "unresolved_escalations": [],
    "scope_gaps": [],
}


@ops_router.get("/analysis")
async def get_analysis(_: str = Depends(require_auth)) -> dict:
    """
    Return intelligence analysis from ops.db.

    Response shape:
    {
        "top_failing_patterns": [{"summary": "...", "count": N}],
        "risk_trend": [{"day": "YYYY-MM-DD", "risk_level": "HIGH"|..., "count": N}],
        "unresolved_escalations": [{"user_id": "...", "timestamp": "...", "summary": "...", "interaction_type": "..."}],
        "scope_gaps": [{"summary": "...", "count": N}]
    }
    Returns empty arrays on any query error.
    """
    try:
        conn = get_ops_connection()

        pattern_rows = conn.execute(
            """
            SELECT summary, COUNT(*) AS count
            FROM interaction_logs
            WHERE agent_used IN ('human_redirect', 'custom')
            GROUP BY summary
            ORDER BY count DESC
            LIMIT 10
            """
        ).fetchall()
        top_failing_patterns = [{"summary": r["summary"], "count": r["count"]} for r in pattern_rows]

        trend_rows = conn.execute(
            """
            SELECT DATE(timestamp) AS day, risk_level, COUNT(*) AS count
            FROM interaction_logs
            WHERE risk_level IS NOT NULL
              AND timestamp >= datetime('now', '-7 days')
            GROUP BY day, risk_level
            ORDER BY day DESC
            """
        ).fetchall()
        risk_trend = [{"day": r["day"], "risk_level": r["risk_level"], "count": r["count"]} for r in trend_rows]

        escalation_rows = conn.execute(
            """
            SELECT user_id, timestamp, summary, interaction_type
            FROM interaction_logs
            WHERE agent_used = 'human_redirect'
              AND timestamp > datetime('now', '-48 hours')
            ORDER BY timestamp DESC
            """
        ).fetchall()
        unresolved_escalations = [
            {
                "user_id": r["user_id"],
                "timestamp": r["timestamp"],
                "summary": r["summary"],
                "interaction_type": r["interaction_type"],
            }
            for r in escalation_rows
        ]

        gap_rows = conn.execute(
            """
            SELECT summary, COUNT(*) AS count
            FROM interaction_logs
            WHERE agent_used = 'custom'
            GROUP BY summary
            ORDER BY count DESC
            LIMIT 10
            """
        ).fetchall()
        scope_gaps = [{"summary": r["summary"], "count": r["count"]} for r in gap_rows]

        return {
            "top_failing_patterns": top_failing_patterns,
            "risk_trend": risk_trend,
            "unresolved_escalations": unresolved_escalations,
            "scope_gaps": scope_gaps,
        }
    except Exception as exc:
        logger.warning("get_analysis query failed, returning empty response: %s", exc)
        return dict(_ZEROED_ANALYSIS)


@ops_router.get("/briefing")
async def get_briefing(_: str = Depends(require_auth)) -> dict:
    """
    Run OpsAnalystAgent over current ops.db data and return structured briefing.
    Result is cached for 5 minutes (CACHE_TTL) to avoid redundant LLM calls.
    """
    now = time.time()
    if _briefing_cache["data"] is not None and (now - _briefing_cache["ts"]) < CACHE_TTL:
        logger.info("get_briefing: returning cached result (age=%.0fs)", now - _briefing_cache["ts"])
        return _briefing_cache["data"]

    try:
        conn = get_ops_connection()

        escalation_rows = conn.execute(
            """
            SELECT user_id, summary
            FROM interaction_logs
            WHERE agent_used = 'human_redirect'
              AND timestamp > datetime('now', '-48 hours')
            ORDER BY timestamp DESC
            """
        ).fetchall()
        recent_escalations = [r["summary"] for r in escalation_rows if r["summary"]]

        gap_rows = conn.execute(
            """
            SELECT summary, COUNT(*) AS count
            FROM interaction_logs
            WHERE agent_used = 'custom'
            GROUP BY summary
            ORDER BY count DESC
            LIMIT 10
            """
        ).fetchall()
        scope_gaps = [{"summary": r["summary"], "count": r["count"]} for r in gap_rows]

        risk_rows = conn.execute(
            """
            SELECT risk_level, COUNT(*) AS count
            FROM interaction_logs
            WHERE risk_level IS NOT NULL
            GROUP BY risk_level
            """
        ).fetchall()
        risk_counts = {r["risk_level"]: r["count"] for r in risk_rows}

        total_row = conn.execute("SELECT COUNT(*) AS cnt FROM interaction_logs").fetchone()
        total = total_row["cnt"] if total_row else 0

        high_risk_rows = conn.execute(
            """
            SELECT user_id, COUNT(*) AS cnt
            FROM interaction_logs
            WHERE risk_level = 'HIGH'
            GROUP BY user_id
            ORDER BY cnt DESC
            LIMIT 5
            """
        ).fetchall()
        high_risk_users = [r["user_id"] for r in high_risk_rows]

        ops_data = {
            "recent_escalations": recent_escalations,
            "scope_gaps": scope_gaps,
            "risk_counts": risk_counts,
            "total_interactions": total,
            "high_risk_users": high_risk_users,
        }

        from app.agents.ops_analyst_agent import OpsAnalystAgent
        result = OpsAnalystAgent().run(ops_data)

        _briefing_cache["data"] = result
        _briefing_cache["ts"] = now
        return result

    except Exception as exc:
        logger.warning("get_briefing failed: %s", exc)
        return {"alerts": [], "recommendations": [], "patterns": [], "health_score": 100}
