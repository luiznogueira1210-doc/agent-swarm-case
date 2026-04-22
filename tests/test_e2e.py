"""
tests/test_e2e.py
End-to-end smoke tests exercising all 4 agent routing paths + guardrail block
through the real FastAPI app with mocked LLM calls.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient


# ── Fixture ───────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client():
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


# ── Test suite ────────────────────────────────────────────────────────────────

class TestE2E:
    @pytest.mark.asyncio
    async def test_knowledge_routing(self, client):
        """InfinitePay question routes to KnowledgeAgent."""
        with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
             patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_run, \
             patch("app.guardrails.guardrails._llm_check") as mock_guard:
            from app.schemas.chat import AgentType
            from app.guardrails.guardrails import GuardrailResult
            mock_classify.return_value = AgentType.KNOWLEDGE
            mock_run.return_value = "InfinitePay has no monthly fees."
            mock_guard.return_value = GuardrailResult(blocked=False)

            resp = await client.post(
                "/chat",
                json={"message": "What are InfinitePay fees for maquininha?", "user_id": "user_001"},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["metadata"]["agent"] == "knowledge"

    @pytest.mark.asyncio
    async def test_customer_support_routing(self, client):
        """Account status query routes to CustomerSupportAgent."""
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
            mock_llm.invoke.return_value = MagicMock(content="Your account is active.")
            mock_get_llm.return_value = mock_llm
            mock_risk.return_value = low_risk

            resp = await client.post(
                "/chat",
                json={"message": "What is my account status for user_001?", "user_id": "user_001"},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["metadata"]["agent"] == "customer_support"

    @pytest.mark.asyncio
    async def test_human_redirect_routing(self, client):
        """Explicit human request routes to HumanRedirectAgent and returns handoff payload."""
        with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
             patch("app.guardrails.guardrails._llm_check") as mock_guard:
            from app.schemas.chat import AgentType
            from app.guardrails.guardrails import GuardrailResult
            mock_classify.return_value = AgentType.ESCALATION
            mock_guard.return_value = GuardrailResult(blocked=False)

            resp = await client.post(
                "/chat",
                json={"message": "I need to speak to a human", "user_id": "user_002"},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["metadata"]["agent"] == "human_redirect"
            handoff = json.loads(body["response"])
            assert handoff["type"] == "human_handoff"
            assert handoff["user_id"] == "user_002"

    @pytest.mark.asyncio
    async def test_guardrail_block(self, client):
        """Profanity in message triggers Stage 1 guardrail block before routing."""
        resp = await client.post(
            "/chat",
            json={"message": "What the fuck is your return policy", "user_id": "user_001"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["metadata"]["agent"] == "guardrails"
        assert "can't help" in body["response"].lower()

    @pytest.mark.asyncio
    async def test_general_routing(self, client):
        """Generic off-topic question is handled without error (any non-error routing accepted)."""
        with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
             patch("app.guardrails.guardrails._llm_check") as mock_guard:
            from app.schemas.chat import AgentType
            from app.guardrails.guardrails import GuardrailResult
            from app.core.prompts import CUSTOM_SCOPE_REFUSAL
            mock_classify.return_value = AgentType.CUSTOM
            mock_guard.return_value = GuardrailResult(blocked=False)

            resp = await client.post(
                "/chat",
                json={"message": "What is the weather in São Paulo?", "user_id": "user_003"},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["agent_used"] == "CUSTOM"
            assert body["response"] == CUSTOM_SCOPE_REFUSAL
            assert body["metadata"]["agent"] == "custom"
