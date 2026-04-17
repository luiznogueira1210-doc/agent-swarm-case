"""
tests/test_phase3_ops_frontend.py — Phase 3 smoke checks.

Verifies:
  1. GET /ops/insights returns the extended payload (total_interactions, high_risk_count,
     human_escalations, custom_refusals, by_agent, by_interaction_type, recent_interactions).
  2. GET / serves app/static/index.html and it contains the ops-panel hooks
     (element IDs, loadOpsInsights fn, showPanel integration, refresh button).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db.ops_db import get_ops_connection, log_interaction


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _wipe_logs() -> None:
    conn = get_ops_connection()
    conn.execute("DELETE FROM interaction_logs")
    conn.commit()


def test_ops_insights_payload_shape(client: TestClient) -> None:
    _wipe_logs()
    log_interaction(user_id="u1", agent_used="KNOWLEDGE", interaction_type="knowledge_query",
                    summary="docs", patterns=[], risk_level=None)
    log_interaction(user_id="u2", agent_used="CUSTOMER_SUPPORT", interaction_type="account_inquiry",
                    summary="balance", patterns=[], risk_level="LOW")
    log_interaction(user_id="u3", agent_used="CUSTOMER_SUPPORT", interaction_type="fraud_signal",
                    summary="wire fraud", patterns=[], risk_level="HIGH")
    log_interaction(user_id="u4", agent_used="ESCALATION", interaction_type="fraud_signal",
                    summary="human", patterns=[], risk_level="HIGH")
    log_interaction(user_id="u5", agent_used="CUSTOM", interaction_type="out_of_scope",
                    summary="refusal", patterns=[], risk_level=None)

    r = client.get("/ops/insights")
    assert r.status_code == 200
    d = r.json()

    expected_keys = {
        "total_interactions",
        "high_risk_count",
        "human_escalations",
        "custom_refusals",
        "by_agent",
        "by_interaction_type",
        "recent_interactions",
    }
    assert expected_keys.issubset(d.keys()), f"missing keys: {expected_keys - set(d.keys())}"

    assert d["total_interactions"] == 5
    assert d["high_risk_count"] == 2
    assert d["human_escalations"] == 1
    assert d["custom_refusals"] == 1
    assert isinstance(d["by_agent"], dict) and d["by_agent"].get("KNOWLEDGE", 0) == 1
    assert isinstance(d["by_interaction_type"], dict) and d["by_interaction_type"].get("account_inquiry", 0) == 1

    assert isinstance(d["recent_interactions"], list)
    assert 1 <= len(d["recent_interactions"]) <= 20
    row = d["recent_interactions"][0]
    for field in ("id", "timestamp", "user_id", "agent_used", "interaction_type", "risk_level", "summary"):
        assert field in row, f"missing field in recent row: {field}"
    ids = [r["id"] for r in d["recent_interactions"]]
    assert ids == sorted(ids, reverse=True)


def test_ops_insights_empty_table(client: TestClient) -> None:
    _wipe_logs()
    r = client.get("/ops/insights")
    assert r.status_code == 200
    d = r.json()
    assert d["total_interactions"] == 0
    assert d["high_risk_count"] == 0
    assert d["human_escalations"] == 0
    assert d["custom_refusals"] == 0
    assert d["by_agent"] == {}
    assert d["by_interaction_type"] == {}
    assert d["recent_interactions"] == []


def test_index_html_contains_ops_hooks(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    html = r.text

    for fragment in [
        'id="ops-panel"',
        'id="ops-skeleton"',
        'id="ops-empty"',
        'id="ops-error"',
        'id="ops-loaded"',
        'id="ops-metrics"',
        'id="ops-by-agent-rows"',
        'id="ops-by-type-rows"',
        'id="ops-recent-tbody"',
        'id="ops-refresh-btn"',
        'id="ops-error-desc"',
        'id="ops-stale-banner"',
    ]:
        assert fragment in html, f"missing HTML hook: {fragment}"

    for sym in [
        "function loadOpsInsights",
        "function renderOps(",
        "function renderOpsError(",
        "function maybeLoadOps(",
        "function setOpsState(",
        "function formatOpsTimestamp(",
        "OPS_FRESH_MS",
        "'/ops/insights'",
        "by_interaction_type",
        "recent_interactions",
    ]:
        assert sym in html, f"missing JS symbol: {sym}"

    assert 'onclick="loadOpsInsights()"' in html
    assert "<!-- Phase 3 will populate this -->" not in html
    assert 'id="chat-panel"' in html
    assert 'id="chat-input"' in html
