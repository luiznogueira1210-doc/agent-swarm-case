"""
app/agents/ops_analyst_agent.py
LLM-backed analyst that reasons over aggregated ops data and produces
actionable alerts, recommendations, patterns, and a health score.
"""
from __future__ import annotations

import json
import logging

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_llm
from app.core.prompts import OPS_ANALYST_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

_EMPTY_RESULT: dict = {
    "alerts": [],
    "recommendations": [],
    "patterns": [],
    "health_score": 100,
}


class OpsAnalystAgent:
    def run(self, ops_data: dict) -> dict:
        """
        Receives ops_data dict with:
          - recent_escalations: list of escalation summaries
          - scope_gaps: list of {summary, count}
          - risk_counts: {HIGH: N, MEDIUM: N, LOW: N}
          - total_interactions: int
          - high_risk_users: list of user_ids with HIGH risk

        Returns:
          {
            "alerts": [...],
            "recommendations": [...],
            "patterns": [...],
            "health_score": 0-100
          }
        """
        try:
            human_content = (
                f"total_interactions: {ops_data.get('total_interactions', 0)}\n"
                f"risk_counts: {json.dumps(ops_data.get('risk_counts', {}))}\n"
                f"high_risk_users: {json.dumps(ops_data.get('high_risk_users', []))}\n"
                f"recent_escalations:\n"
                + "\n".join(f"  - {s}" for s in ops_data.get("recent_escalations", []))
                + "\nscope_gaps:\n"
                + "\n".join(
                    f"  - [{g['count']}x] {g['summary']}"
                    for g in ops_data.get("scope_gaps", [])
                )
            )

            llm = get_llm(temperature=0.0)
            response = llm.invoke([
                SystemMessage(content=OPS_ANALYST_SYSTEM_PROMPT),
                HumanMessage(content=human_content),
            ])

            raw = response.content
            if isinstance(raw, list):
                raw = "".join(
                    item.get("text", "") if isinstance(item, dict) else str(item)
                    for item in raw
                )

            logger.info("OpsAnalystAgent raw response: %s", raw)

            # strip markdown fences if the LLM wrapped the JSON
            raw = raw.strip()
            if raw.startswith("```"):
                raw = raw.split("```")[1]
                if raw.startswith("json"):
                    raw = raw[4:]
            raw = raw.strip()

            try:
                result = json.loads(raw)
            except Exception as e:
                logger.error("OpsAnalystAgent JSON parse failed: %s", e)
                return dict(_EMPTY_RESULT)
            result.setdefault("alerts", [])
            result.setdefault("recommendations", [])
            result.setdefault("patterns", [])
            result.setdefault("health_score", 100)
            logger.info(
                "OpsAnalystAgent: health_score=%s alerts=%d recommendations=%d",
                result["health_score"],
                len(result["alerts"]),
                len(result["recommendations"]),
            )
            return result

        except Exception as exc:
            logger.warning("OpsAnalystAgent failed: %s", exc)
            return dict(_EMPTY_RESULT)
