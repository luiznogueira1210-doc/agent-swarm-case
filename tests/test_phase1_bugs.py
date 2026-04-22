"""
tests/test_phase1_bugs.py
Phase 1 bug fix tests: ops empty state and response schema shape.
"""
from __future__ import annotations

import sqlite3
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


_REQUIRED_KEYS = {
    "total_interactions",
    "high_risk_count",
    "human_escalations",
    "custom_refusals",
    "by_agent",
    "by_interaction_type",
    "recent_interactions",
}


class TestOpsInsightsEmptyState:
    @pytest.mark.asyncio
    async def test_ops_insights_empty_db_returns_zeroed_response(self, client):
        """GET /ops/insights returns valid zeroed response when ops.db has no records."""
        import app.db.ops_db as ops_db_mod

        conn = ops_db_mod.get_ops_connection()
        conn.execute("DELETE FROM interaction_logs")
        conn.commit()

        response = await client.get("/ops/insights")
        assert response.status_code == 200
        body = response.json()
        assert body["total_interactions"] == 0
        assert body["high_risk_count"] == 0
        assert body["human_escalations"] == 0
        assert body["custom_refusals"] == 0
        assert body["by_agent"] == {}
        assert body["by_interaction_type"] == {}
        assert body["recent_interactions"] == []

    @pytest.mark.asyncio
    async def test_ops_insights_schema_shape_always_present(self, client):
        """All required keys are present in response regardless of db state."""
        response = await client.get("/ops/insights")
        assert response.status_code == 200
        body = response.json()
        assert _REQUIRED_KEYS.issubset(body.keys())

    @pytest.mark.asyncio
    async def test_ops_insights_query_error_returns_zeroed_response(self, client):
        """Query errors return zeroed response instead of 500."""
        with patch("app.api.ops.get_ops_connection") as mock_conn:
            mock_conn.side_effect = Exception("DB connection failed")
            response = await client.get("/ops/insights")
        assert response.status_code == 200
        body = response.json()
        assert _REQUIRED_KEYS.issubset(body.keys())
        assert body["total_interactions"] == 0
