"""
tests/test_phase2.py
Integration tests for Phase 2 — Risk/Fraud Signal Agent.

Tests:
1. LOW risk path: user_001 support query → metadata["agent"] == "customer_support", string response
2. HIGH risk path: user_003 support query → metadata["agent"] == "human_redirect", payload has "risk_context"
3. HumanRedirectAgent interface: context kwarg works, backward-compatible without context
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient


@pytest_asyncio.fixture
async def client():
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


class TestRiskAgent:
    @pytest.mark.asyncio
    async def test_low_risk_path_returns_customer_support_response(self, client):
        """LOW risk: user_001 gets a normal customer_support response."""
        from app.agents.risk_agent import RiskAssessment

        low_risk = RiskAssessment(
            risk_level="LOW",
            signals=[],
            reasoning="No risk signals detected.",
            recommended_action="Proceed normally.",
            human_briefing="No significant risk signals.",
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
            mock_llm.invoke.return_value = MagicMock(content="Your account balance is 1500.")
            mock_get_llm.return_value = mock_llm
            mock_risk.return_value = low_risk

            resp = await client.post(
                "/chat",
                json={"message": "What is my balance?", "user_id": "user_001"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["metadata"]["agent"] == "customer_support"
        assert isinstance(body["response"], str)
        assert len(body["response"]) > 0

    @pytest.mark.asyncio
    async def test_high_risk_path_returns_human_redirect_with_risk_context(self, client):
        """HIGH risk: user_003 gets routed to human_redirect with risk_context in payload."""
        from app.agents.risk_agent import RiskAssessment

        high_risk = RiskAssessment(
            risk_level="HIGH",
            signals=["suspended account", "balance=0", "chargebacks detected"],
            reasoning="Account is suspended with zero balance and multiple chargebacks.",
            recommended_action="Escalate to human agent immediately.",
            human_briefing="User account is suspended with 0 balance and multiple chargebacks. Immediate human review required.",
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
            mock_llm.invoke.return_value = MagicMock(content="I found your account details.")
            mock_get_llm.return_value = mock_llm
            mock_risk.return_value = high_risk

            resp = await client.post(
                "/chat",
                json={"message": "What is my balance?", "user_id": "user_003"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["metadata"]["agent"] == "human_redirect"
        payload = json.loads(body["response"])
        assert "risk_context" in payload
        assert "suspended" in payload["risk_context"].lower() or len(payload["risk_context"]) > 0

    @pytest.mark.asyncio
    async def test_human_redirect_agent_context_kwarg_included_in_payload(self, client):
        """HumanRedirectAgent.run() with context kwarg includes risk_context in returned payload."""
        from app.agents.human_redirect_agent import HumanRedirectAgent

        agent = HumanRedirectAgent()
        briefing = "User has suspended account and multiple chargebacks."
        payload = agent.run("I need help", "user_003", context=briefing)

        assert payload["type"] == "human_handoff"
        assert payload["user_id"] == "user_003"
        assert "risk_context" in payload
        assert payload["risk_context"] == briefing

    @pytest.mark.asyncio
    async def test_human_redirect_agent_backward_compatible_without_context(self, client):
        """HumanRedirectAgent.run() without context arg has no risk_context key."""
        from app.agents.human_redirect_agent import HumanRedirectAgent

        agent = HumanRedirectAgent()
        payload = agent.run("I need help", "user_001")

        assert payload["type"] == "human_handoff"
        assert "risk_context" not in payload
