"""
tests/test_phase3_ops.py
Integration tests for Phase 3: Operations Intelligence Agent.
- Verifies interaction_logs row is written after POST /chat (BackgroundTasks fires)
- Verifies GET /ops/insights returns correct aggregated shape
All LLM calls are mocked.
"""
import sqlite3
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.agents.ops_intelligence_agent import OpsClassification

client = TestClient(app)

MOCK_CLASSIFICATION = OpsClassification(
    interaction_type="general_question",
    summary="User asked a general knowledge question.",
    patterns=["general inquiry"],
)


@pytest.fixture(autouse=True)
def reset_ops_db_fixture(monkeypatch):
    """Ensure ops_db uses a fresh in-memory SQLite for every test."""
    import app.db.ops_db as ops_db_module
    if ops_db_module._conn is not None:
        try:
            ops_db_module._conn.close()
        except Exception:
            pass
        ops_db_module._conn = None
    _original_connect = sqlite3.connect
    monkeypatch.setattr(
        "app.db.ops_db.sqlite3.connect",
        lambda path, **kwargs: _original_connect(":memory:", **kwargs),
    )
    yield
    if ops_db_module._conn is not None:
        try:
            ops_db_module._conn.close()
        except Exception:
            pass
        ops_db_module._conn = None


@patch("app.agents.ops_intelligence_agent.OperationsIntelligenceAgent.run", return_value=MOCK_CLASSIFICATION)
@patch("app.agents.knowledge_agent.KnowledgeAgent.run", return_value="Paris is the capital of France.")
@patch("app.agents.router.RouterAgent.classify")
def test_ops_logging_occurs_after_chat(mock_classify, mock_knowledge, mock_ops_run):
    """POST /chat should write one row to interaction_logs via BackgroundTasks."""
    from app.schemas.chat import AgentType
    mock_classify.return_value = AgentType.KNOWLEDGE

    response = client.post("/chat", json={"message": "What is the capital of France?", "user_id": "test_user"})
    assert response.status_code == 200

    # BackgroundTasks run synchronously in TestClient — row must be present now
    from app.db.ops_db import get_ops_connection
    conn = get_ops_connection()
    rows = conn.execute("SELECT * FROM interaction_logs").fetchall()
    assert len(rows) == 1, f"Expected 1 row in interaction_logs, got {len(rows)}"
    row = rows[0]
    assert row["user_id"] == "test_user"
    assert row["agent_used"] == "knowledge"
    assert row["interaction_type"] == "general_question"
    assert row["risk_level"] is None


@patch("app.agents.ops_intelligence_agent.OperationsIntelligenceAgent.run", return_value=MOCK_CLASSIFICATION)
@patch("app.agents.knowledge_agent.KnowledgeAgent.run", return_value="Some answer.")
@patch("app.agents.router.RouterAgent.classify")
def test_ops_insights_aggregation(mock_classify, mock_knowledge, mock_ops_run):
    """GET /ops/insights should return correct aggregated counts."""
    from app.schemas.chat import AgentType
    mock_classify.return_value = AgentType.KNOWLEDGE

    client.post("/chat", json={"message": "Question 1", "user_id": "user_a"})
    client.post("/chat", json={"message": "Question 2", "user_id": "user_b"})

    response = client.get("/ops/insights")
    assert response.status_code == 200
    data = response.json()

    assert "total_interactions" in data
    assert "by_agent" in data
    assert "by_interaction_type" in data
    assert data["total_interactions"] == 2
    assert data["by_agent"].get("knowledge") == 2
    assert data["by_interaction_type"].get("general_question") == 2


@patch("app.agents.ops_intelligence_agent.OperationsIntelligenceAgent.run", side_effect=RuntimeError("LLM error"))
@patch("app.agents.knowledge_agent.KnowledgeAgent.run", return_value="Answer.")
@patch("app.agents.router.RouterAgent.classify")
def test_ops_failure_does_not_affect_chat_response(mock_classify, mock_knowledge, mock_ops_run_fail):
    """If OperationsIntelligenceAgent raises, the chat response must still succeed."""
    from app.schemas.chat import AgentType
    mock_classify.return_value = AgentType.KNOWLEDGE

    response = client.post("/chat", json={"message": "Any question", "user_id": "user_c"})
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
