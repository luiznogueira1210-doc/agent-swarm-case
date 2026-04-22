"""
tests/test_custom_refusal.py
Tests that off-topic messages are routed to the CUSTOM agent and return the
CUSTOM_SCOPE_REFUSAL string without ever invoking KnowledgeAgent.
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
async def test_off_topic_returns_scope_refusal(client):
    """Off-topic message routed as CUSTOM → response body contains CUSTOM_SCOPE_REFUSAL."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.guardrails.guardrails._llm_check") as mock_guard:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        from app.core.prompts import CUSTOM_SCOPE_REFUSAL
        mock_classify.return_value = AgentType.CUSTOM
        mock_guard.return_value = GuardrailResult(blocked=False)

        resp = await client.post("/chat", json={"message": "Who won the Brasileirao?", "user_id": "user_001"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["response"] == CUSTOM_SCOPE_REFUSAL


@pytest.mark.asyncio
async def test_custom_refusal_agent_used_field(client):
    """Off-topic message routed as CUSTOM → agent_used field is 'CUSTOM'."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.guardrails.guardrails._llm_check") as mock_guard:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        mock_classify.return_value = AgentType.CUSTOM
        mock_guard.return_value = GuardrailResult(blocked=False)

        resp = await client.post("/chat", json={"message": "Who won the Brasileirao?", "user_id": "user_001"})

    assert resp.status_code == 200
    assert resp.json()["agent_used"] == "CUSTOM"


@pytest.mark.asyncio
async def test_custom_refusal_no_llm_call(client):
    """CUSTOM route must never invoke KnowledgeAgent.run."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.guardrails.guardrails._llm_check") as mock_guard, \
         patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_knowledge:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        mock_classify.return_value = AgentType.CUSTOM
        mock_guard.return_value = GuardrailResult(blocked=False)

        await client.post("/chat", json={"message": "Who won the Brasileirao?", "user_id": "user_001"})

    mock_knowledge.assert_not_called()
