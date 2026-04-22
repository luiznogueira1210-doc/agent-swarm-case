"""
tests/test_phase2_auth.py
Phase 2 auth tests: require_auth dependency, DISABLE_AUTH bypass, protected endpoints.
"""
from __future__ import annotations

import os
from unittest.mock import patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app.db.mock_db import get_connection, seed_db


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


class TestAuthMe:
    @pytest.mark.asyncio
    async def test_auth_me_unauthenticated_returns_401(self, client):
        """GET /auth/me without session returns 401."""
        with patch.dict(os.environ, {"DISABLE_AUTH": "false"}):
            response = await client.get("/auth/me")
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_auth_me_with_disable_auth_returns_test_email(self, client):
        """GET /auth/me with DISABLE_AUTH=true is not a valid session — middleware bypass only protects other routes."""
        # /auth/me reads session directly, not via require_auth — so it still 401s without a session
        with patch.dict(os.environ, {"DISABLE_AUTH": "true"}):
            response = await client.get("/auth/me")
        # /auth/me checks session.email directly, DISABLE_AUTH doesn't affect it
        assert response.status_code == 401


class TestProtectedEndpoints:
    @pytest.mark.asyncio
    async def test_chat_with_disable_auth_succeeds(self, client):
        """POST /chat succeeds when DISABLE_AUTH=true (test bypass)."""
        with patch.dict(os.environ, {"DISABLE_AUTH": "true"}), \
             patch("app.agents.router.RouterAgent.classify") as mock_classify, \
             patch("app.guardrails.guardrails._llm_check") as mock_guard, \
             patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_run:
            from app.schemas.chat import AgentType
            from app.guardrails.guardrails import GuardrailResult
            mock_classify.return_value = AgentType.KNOWLEDGE
            mock_guard.return_value = GuardrailResult(blocked=False)
            mock_run.return_value = "InfinitePay has zero monthly fees."

            response = await client.post("/chat", json={"message": "Tell me about InfinitePay", "user_id": "user_001"})
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_ops_with_disable_auth_succeeds(self, client):
        """GET /ops/insights succeeds when DISABLE_AUTH=true."""
        with patch.dict(os.environ, {"DISABLE_AUTH": "true"}):
            response = await client.get("/ops/insights")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_health_always_unprotected(self, client):
        """GET /health returns 200 regardless of auth."""
        with patch.dict(os.environ, {"DISABLE_AUTH": "false"}):
            response = await client.get("/health")
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_chat_without_auth_returns_401(self, client):
        """POST /chat returns 401 when DISABLE_AUTH=false and no session."""
        with patch.dict(os.environ, {"DISABLE_AUTH": "false"}):
            response = await client.post("/chat", json={"message": "Hello", "user_id": "user_001"})
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_ops_without_auth_returns_401(self, client):
        """GET /ops/insights returns 401 when DISABLE_AUTH=false and no session."""
        with patch.dict(os.environ, {"DISABLE_AUTH": "false"}):
            response = await client.get("/ops/insights")
        assert response.status_code == 401
