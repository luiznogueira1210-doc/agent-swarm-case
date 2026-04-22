"""
tests/test_ops_extended.py
Extended ops/insights tests: non-fatal failure handling, interaction count
accumulation, and response shape validation.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db.mock_db import get_connection, seed_db


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def reseed_db():
    conn = get_connection()
    conn.execute("DELETE FROM transactions")
    conn.execute("DELETE FROM accounts")
    conn.commit()
    seed_db(conn)
    yield


@pytest_asyncio.fixture
async def client():
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ops_failure_silent(client):
    """OperationsIntelligenceAgent failure is non-fatal — /chat still returns 200."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.guardrails.guardrails._llm_check") as mock_guard, \
         patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_run, \
         patch("app.agents.ops_intelligence_agent.OperationsIntelligenceAgent.run") as mock_ops:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        mock_classify.return_value = AgentType.KNOWLEDGE
        mock_guard.return_value = GuardrailResult(blocked=False)
        mock_run.return_value = "InfinitePay has zero monthly fees."
        mock_ops.side_effect = Exception("LLM down")

        resp = await client.post(
            "/chat",
            json={"message": "What are InfinitePay fees?", "user_id": "user_001"},
        )

    assert resp.status_code == 200
    body = resp.json()
    assert "response" in body
    assert "agent_used" in body


@pytest.mark.asyncio
async def test_insights_counts_increment(client):
    """Three /chat requests → GET /ops/insights total_interactions >= 3."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.guardrails.guardrails._llm_check") as mock_guard, \
         patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_run, \
         patch("app.agents.ops_intelligence_agent.OperationsIntelligenceAgent.run") as mock_ops:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        from app.agents.ops_intelligence_agent import OpsClassification
        mock_classify.return_value = AgentType.KNOWLEDGE
        mock_guard.return_value = GuardrailResult(blocked=False)
        mock_run.return_value = "InfinitePay fees are 0."
        mock_ops.return_value = OpsClassification(
            interaction_type="general_question",
            summary="User asked about fees.",
            patterns=["fee inquiry"],
        )

        for _ in range(3):
            await client.post("/chat", json={"message": "What are fees?", "user_id": "user_001"})

    resp = await client.get("/ops/insights")
    assert resp.status_code == 200
    assert resp.json()["total_interactions"] >= 3


@pytest.mark.asyncio
async def test_insights_response_shape(client):
    """GET /ops/insights returns all required top-level keys."""
    resp = await client.get("/ops/insights")
    assert resp.status_code == 200
    body = resp.json()
    required_keys = {
        "total_interactions",
        "by_agent",
        "by_interaction_type",
        "high_risk_count",
        "human_escalations",
        "custom_refusals",
        "recent_interactions",
    }
    assert required_keys.issubset(body.keys())
