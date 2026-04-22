"""
tests/test_risk_agent.py
Unit tests for RiskAgent structured-output evaluation and CustomerSupportAgent
risk-driven routing. All LLM calls are mocked — no API keys required.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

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


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_assessment(risk_level: str):
    from app.agents.risk_agent import RiskAssessment
    return RiskAssessment(
        risk_level=risk_level,
        signals=[f"{risk_level.lower()} signal"],
        reasoning="mocked",
        recommended_action="none",
        human_briefing="No significant risk signals" if risk_level == "LOW" else f"{risk_level} risk detected",
    )


# ── Tests ─────────────────────────────────────────────────────────────────────

def test_low_risk():
    """Clean account + normal transactions → mock returns LOW."""
    with patch("app.agents.risk_agent.get_llm") as mock_get_llm:
        mock_llm = MagicMock()
        mock_llm.with_structured_output.return_value.invoke.return_value = _make_assessment("LOW")
        mock_get_llm.return_value = mock_llm

        from app.agents.risk_agent import RiskAgent
        result = RiskAgent().run("user_001", {"status": "active", "balance": 5000.0}, [], "What is my balance?")
        assert result.risk_level == "LOW"


def test_medium_risk():
    """Active account + chargebacks → mock returns MEDIUM."""
    with patch("app.agents.risk_agent.get_llm") as mock_get_llm:
        mock_llm = MagicMock()
        mock_llm.with_structured_output.return_value.invoke.return_value = _make_assessment("MEDIUM")
        mock_get_llm.return_value = mock_llm

        from app.agents.risk_agent import RiskAgent
        txns = [{"type": "chargeback", "amount": -300.0, "description": "Chargeback contestação"}]
        result = RiskAgent().run("user_004", {"status": "active", "balance": 800.0}, txns, "Show my transactions")
        assert result.risk_level == "MEDIUM"


def test_high_risk():
    """Suspended account + estorno_total → mock returns HIGH."""
    with patch("app.agents.risk_agent.get_llm") as mock_get_llm:
        mock_llm = MagicMock()
        mock_llm.with_structured_output.return_value.invoke.return_value = _make_assessment("HIGH")
        mock_get_llm.return_value = mock_llm

        from app.agents.risk_agent import RiskAgent
        txns = [
            {"type": "debit", "amount": -48000.0, "description": "Saque suspeito A"},
            {"type": "credit", "amount": 48000.0, "description": "Estorno total"},
        ]
        result = RiskAgent().run("user_003", {"status": "suspended", "balance": 0.0}, txns, "What is my status?")
        assert result.risk_level == "HIGH"


def test_high_risk_triggers_human_redirect():
    """CustomerSupportAgent.run with user_003; mocked HIGH risk → returns human_handoff dict."""
    with patch("app.agents.risk_agent.RiskAgent.run") as mock_risk, \
         patch("app.agents.customer_support_agent.get_llm") as mock_get_llm:
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="Your account is suspended.")
        mock_get_llm.return_value = mock_llm
        mock_risk.return_value = _make_assessment("HIGH")

        from app.agents.customer_support_agent import CustomerSupportAgent
        result, assessment = CustomerSupportAgent().run("What is my account status?", "user_003")
        assert isinstance(result, dict)
        assert result["type"] == "human_handoff"
        assert "risk_context" in result


def test_medium_risk_passthrough():
    """CustomerSupportAgent with user_004; mocked MEDIUM risk → returns string response."""
    with patch("app.agents.risk_agent.RiskAgent.run") as mock_risk, \
         patch("app.agents.customer_support_agent.get_llm") as mock_get_llm:
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="You have 2 chargebacks on your account.")
        mock_get_llm.return_value = mock_llm
        mock_risk.return_value = _make_assessment("MEDIUM")

        from app.agents.customer_support_agent import CustomerSupportAgent
        result, assessment = CustomerSupportAgent().run("Show my transactions", "user_004")
        assert isinstance(result, str)
        assert result == "You have 2 chargebacks on your account."
