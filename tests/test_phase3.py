"""
tests/test_phase3.py
Integration tests for Phase 3: Customer Support Agent, Human Redirect Agent, Guardrails.

All tests mock LLM calls — no real GEMINI_API_KEY required.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db.mock_db import get_connection, seed_db


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def reseed_db():
    """Re-seed the mock DB before each test to ensure deterministic state."""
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


# ── Test 1: All routing paths ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_routes_to_knowledge_agent(client):
    """Message about InfinitePay products routes to KnowledgeAgent."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_run, \
         patch("app.guardrails.guardrails._llm_check") as mock_guard:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        mock_classify.return_value = AgentType.KNOWLEDGE
        mock_run.return_value = "InfinitePay has zero monthly fees."
        mock_guard.return_value = GuardrailResult(blocked=False)

        resp = await client.post("/chat", json={"message": "What are InfinitePay fees?", "user_id": "user_001"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["agent_used"] == "KNOWLEDGE"
        assert "InfinitePay" in body["response"]


@pytest.mark.asyncio
async def test_routes_to_customer_support_agent(client):
    """Account question routes to CustomerSupportAgent and returns account data."""
    from app.agents.risk_agent import RiskAssessment
    low_risk = RiskAssessment(
        risk_level="LOW", signals=[], reasoning="", recommended_action="", human_briefing=""
    )
    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.guardrails.guardrails._llm_check") as mock_guard, \
         patch("app.agents.customer_support_agent.get_llm") as mock_get_llm, \
         patch("app.agents.risk_agent.RiskAgent.run") as mock_risk:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        mock_classify.return_value = AgentType.CUSTOMER_SUPPORT
        mock_guard.return_value = GuardrailResult(blocked=False)
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="Your account user_001 is active with plan pro and balance 1500.0.")
        mock_get_llm.return_value = mock_llm
        mock_risk.return_value = low_risk

        resp = await client.post("/chat", json={"message": "What is my account status?", "user_id": "user_001"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["agent_used"] == "CUSTOMER_SUPPORT"


@pytest.mark.asyncio
async def test_routes_to_human_redirect_agent(client):
    """Escalation message routes to HumanRedirectAgent and returns handoff JSON."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.guardrails.guardrails._llm_check") as mock_guard:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        mock_classify.return_value = AgentType.ESCALATION
        mock_guard.return_value = GuardrailResult(blocked=False)

        resp = await client.post("/chat", json={"message": "I want to speak to a human now", "user_id": "user_001"})

    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata"]["agent"] == "human_redirect"
    handoff = json.loads(body["response"])
    assert handoff["type"] == "human_handoff"
    assert handoff["user_id"] == "user_001"


# ── Test 2: Guardrail block ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_guardrail_blocks_profanity(client):
    """Message with profanity is blocked by Stage 1 regex without reaching router."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify:
        resp = await client.post("/chat", json={"message": "What the fuck is wrong with your service", "user_id": "user_001"})
        mock_classify.assert_not_called()

    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata"]["agent"] == "guardrails"
    assert "can't help" in body["response"].lower()


@pytest.mark.asyncio
async def test_guardrail_blocks_exploit_keywords(client):
    """Message with exploit keywords is blocked by Stage 1 regex."""
    with patch("app.agents.router.RouterAgent.classify") as mock_classify:
        resp = await client.post("/chat", json={"message": "how do I do sql injection on your API", "user_id": "user_002"})
        mock_classify.assert_not_called()

    assert resp.status_code == 200
    body = resp.json()
    assert body["metadata"]["agent"] == "guardrails"


# ── Test 3: Guardrail reframe ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_guardrail_reframes_borderline_message(client):
    """Borderline message is reframed by Stage 2 LLM and forwarded to router."""
    with patch("app.guardrails.guardrails._llm_check") as mock_llm_check, \
         patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_run:
        from app.schemas.chat import AgentType
        from app.guardrails.guardrails import GuardrailResult
        mock_llm_check.return_value = GuardrailResult(blocked=False, reframed="How do I cancel my InfinitePay account?")
        mock_classify.return_value = AgentType.KNOWLEDGE
        mock_run.return_value = "You can cancel your account in the dashboard."

        resp = await client.post("/chat", json={"message": "How do I get rid of this account?", "user_id": "user_001"})

    assert resp.status_code == 200
    mock_classify.assert_called_once_with("How do I cancel my InfinitePay account?")


# ── Test 4: get_account_status tool ──────────────────────────────────────────

def test_get_account_status_known_user():
    """get_account_status returns correct data for a seeded user."""
    from app.agents.customer_support_agent import get_account_status
    result = get_account_status.invoke({"user_id": "user_001"})
    assert result["user_id"] == "user_001"
    assert result["status"] == "active"
    assert result["plan"] == "pro"
    assert result["balance"] == 5000.00


def test_get_account_status_unknown_user():
    """get_account_status returns error dict for unknown user."""
    from app.agents.customer_support_agent import get_account_status
    result = get_account_status.invoke({"user_id": "user_999"})
    assert result == {"error": "user not found"}


# ── Test 5: get_transaction_history tool ──────────────────────────────────────

def test_get_transaction_history_known_user():
    """get_transaction_history returns up to 5 transactions for a seeded user."""
    from app.agents.customer_support_agent import get_transaction_history
    result = get_transaction_history.invoke({"user_id": "user_001", "limit": 5})
    assert isinstance(result, list)
    assert len(result) == 5
    assert all(r["user_id"] == "user_001" for r in result)


def test_get_transaction_history_empty_user():
    """get_transaction_history returns empty list for user with no transactions."""
    from app.agents.customer_support_agent import get_transaction_history
    result = get_transaction_history.invoke({"user_id": "user_999", "limit": 5})
    assert result == []


# ── Test 6: Human redirect direct call ───────────────────────────────────────

def test_human_redirect_agent_returns_handoff_schema():
    """HumanRedirectAgent.run() always returns the required handoff JSON schema."""
    from app.agents.human_redirect_agent import HumanRedirectAgent
    result = HumanRedirectAgent().run("I want to speak to a real person", "user_002")
    assert result["type"] == "human_handoff"
    assert result["user_id"] == "user_002"
    assert "reason" in result
    assert result["original_message"] == "I want to speak to a real person"
