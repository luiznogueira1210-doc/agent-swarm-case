# Testing Patterns

**Analysis Date:** 2026-04-17

## Test Framework

**Runner:**
- pytest [version from requirements.txt not pinned]
- Config: `pytest.ini`
  ```ini
  [pytest]
  asyncio_mode = auto
  ```

**Async Support:**
- `pytest-asyncio` plugin for async test support
- Tests marked with `@pytest.mark.asyncio` for async functions
- Automatic event loop handling via `asyncio_mode = auto`

**Assertion Library:**
- Standard pytest assertions (assert statements)

**Run Commands:**
```bash
pytest tests/ -v                    # Run all tests
pytest tests/test_phase1.py -v     # Run single file
pytest tests/test_e2e.py -v        # Run E2E tests
```

## Test File Organization

**Location:**
- Co-located in `tests/` directory at project root
- Separate from source code (not inline with `app/`)

**Naming:**
- Pattern: `test_[feature].py`
- Examples: `test_phase1.py`, `test_knowledge_agent.py`, `test_phase3_ops.py`
- Test phases accumulated (earlier tests not replaced)

**Test Root Structure:**
```
tests/
├── __init__.py                     # Package marker (empty)
├── test_phase1.py                  # Foundation smoke tests
├── test_phase2.py                  # Phase 2 features
├── test_knowledge_agent.py         # RAG pipeline & Knowledge Agent
├── test_phase3.py                  # Phase 3 agents + guardrails
├── test_phase3_ops.py              # Operations Intelligence
├── test_phase3_ops_frontend.py     # Operations frontend integration
└── test_e2e.py                     # End-to-end all agents
```

## Test Structure

**Suite Organization:**
- Classes group related tests: `class TestHealth:`, `class TestChat:`, `class TestE2E:`
- Flat test functions for isolated checks: `def test_ingest_constants():`, `def test_get_account_status_known_user():`

**Module Docstring Pattern:**
- All test modules include header docstring explaining coverage scope
  ```python
  """
  tests/test_phase3.py
  Integration tests for Phase 3: Customer Support Agent, Human Redirect Agent, Guardrails.

  All tests mock LLM calls — no real GEMINI_API_KEY required.
  """
  ```

**Test Structure Example:**
```python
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
```

**Setup/Fixtures:**
- Pytest fixtures defined at module scope using `@pytest.fixture` and `@pytest_asyncio.fixture`
- Common fixtures:
  - `app`: FastAPI application instance (scope="module")
  - `client`: AsyncClient for HTTP testing (async fixture)
  - `reseed_db`: Re-seed mock database before each test (autouse=True)

**Fixture Example:**
```python
@pytest.fixture(scope="module")
def app():
    from app.main import app as fastapi_app
    return fastapi_app

@pytest_asyncio.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

@pytest.fixture(autouse=True)
def reseed_db():
    """Re-seed the mock DB before each test to ensure deterministic state."""
    conn = get_connection()
    conn.execute("DELETE FROM transactions")
    conn.execute("DELETE FROM accounts")
    conn.commit()
    seed_db(conn)
    yield
```

## Mocking

**Framework:** `unittest.mock` (Python standard library)

**Mocking Tools Used:**
- `MagicMock`: auto-generates return values for method calls
- `patch()`: context manager to replace objects with mocks
- `patch.dict()`: replace dictionary entries (e.g., environment variables)
- `PropertyMock`: mock properties on classes
- `AsyncMock`: for async functions (imported but not heavily used; asyncio_mode handles it)

**Common Mocking Patterns:**

1. **Patch with context manager:**
   ```python
   with patch("app.api.chat.RouterAgent") as mock_router_cls:
       mock_router = MagicMock()
       mock_router.classify.return_value = "KNOWLEDGE"
       mock_router_cls.return_value = mock_router
       # ... test code ...
   ```

2. **Multiple patches:**
   ```python
   with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
        patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_run, \
        patch("app.guardrails.guardrails._llm_check") as mock_guard:
       # ... test code ...
   ```

3. **Patch with side_effect for exceptions:**
   ```python
   with patch("app.api.chat.RouterAgent") as mock_router_cls:
       mock_router = MagicMock()
       mock_router.classify.side_effect = Exception("LLM unavailable")
       mock_router_cls.return_value = mock_router
       # ... test code expects 503 error ...
   ```

4. **Environment variable patching:**
   ```python
   with patch.dict(os.environ, {"USE_1PASSWORD": "true", "GEMINI_API_KEY": ""}):
       # ... test code ...
   ```

**What to Mock:**
- **LLM calls**: Always mocked (RouterAgent.classify, guardrails._llm_check, agent executors)
- **External APIs**: Tavily web search, 1Password connector
- **Tool execution**: When testing agent orchestration, mock tool results

**What NOT to Mock:**
- **Database operations**: Real in-memory mock DB used (seeded before each test)
- **Pydantic validation**: Let Pydantic validate schemas
- **Internal helpers**: Router logic, guardrails regex, tool definitions

**Mock Isolation Example:**
```python
def test_knowledge_agent_run_uses_rag():
    """KnowledgeAgent.run() should return a string response."""
    from app.agents.knowledge_agent import KnowledgeAgent

    mock_executor = MagicMock()
    mock_executor.invoke = MagicMock(
        return_value={"output": "InfinitePay maquininha starts at R$89."}
    )

    agent = KnowledgeAgent()
    agent._executor = mock_executor  # Inject mock to isolate function

    result = agent.run("What is the price of maquininha?")
    assert isinstance(result, str)
    assert result == "InfinitePay maquininha starts at R$89."
    mock_executor.invoke.assert_called_once_with({"input": "What is the price of maquininha?"})
```

## Test Directory Structure

| Directory | Purpose |
|-----------|---------|
| `tests/` | All integration and unit tests; pytest discovers files starting with `test_` |

## Test Utilities Catalog

No shared test utility modules detected. Tests use:
- Direct imports from `app/` for agents, schemas, database
- Fixtures from pytest for setup/teardown
- Standard mock assertions for verification

**Base fixture:** No base test class; `reseed_db` fixture in `test_phase3.py` seeds the mock database before each test using:
- `app.db.mock_db.get_connection()` — get in-memory SQLite connection
- `app.db.mock_db.seed_db(conn)` — insert deterministic test data

**Most-used fixtures:**
1. `client` — AsyncClient for HTTP endpoint testing (available in all integration tests)
2. `app` — FastAPI application instance (imported as needed)
3. `reseed_db` — automatic database re-seeding (autouse=True in test_phase3.py)

## Test Types

**Integration Tests (Dominant):**
- Exercise full FastAPI application with mocked LLM
- Test endpoint request/response cycle
- Mock only external services (LLM, web search APIs)
- Examples: `test_phase1.py`, `test_phase3.py`, `test_e2e.py`
- Files: `tests/test_phase*.py`

**Unit Tests:**
- Isolated component testing (agents, tools, guardrails)
- Example: `test_knowledge_agent_run_uses_rag()` — test agent executor invocation
- Example: `test_ingest_constants()` — verify constants
- Files: scattered across test files (not grouped separately)

**Schema/Validation Tests:**
- Pydantic model validation
- Enum value verification
- Example: `TestChatResponseSchema` in `test_phase1.py`

**E2E Tests:**
- All 4 agent routing paths in single test suite
- Guardrail integration with router
- File: `tests/test_e2e.py` (`class TestE2E`)

## Common Patterns

**Async Testing:**
```python
@pytest.mark.asyncio
async def test_post_chat_valid_payload_knowledge_agent(self, client):
    with patch("app.api.chat.RouterAgent") as mock_router_cls:
        mock_router = MagicMock()
        mock_router.classify.return_value = "KNOWLEDGE"
        mock_router_cls.return_value = mock_router

        payload = {"message": "What is our refund policy?", "user_id": "user-001"}
        response = await client.post("/chat", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["agent_used"] == "KNOWLEDGE"
```

**Error Testing:**
```python
@pytest.mark.asyncio
async def test_post_chat_llm_failure_returns_503(self, client):
    with patch("app.api.chat.RouterAgent") as mock_router_cls:
        mock_router = MagicMock()
        mock_router.classify.side_effect = Exception("LLM unavailable")
        mock_router_cls.return_value = mock_router

        payload = {"message": "Hello", "user_id": "user-002"}
        response = await client.post("/chat", json=payload)

    assert response.status_code == 503
```

**Database Isolation:**
```python
@pytest.fixture(autouse=True)
def reseed_db():
    """Re-seed the mock DB before each test to ensure deterministic state."""
    conn = get_connection()
    conn.execute("DELETE FROM transactions")
    conn.execute("DELETE FROM accounts")
    conn.commit()
    seed_db(conn)
    yield  # Test runs here
```

**Pydantic Validation Testing:**
```python
def test_chat_request_requires_message_and_user_id(self):
    from app.schemas.chat import ChatRequest
    import pydantic

    with pytest.raises(pydantic.ValidationError):
        ChatRequest(message="hi")  # Missing user_id

    req = ChatRequest(message="hi", user_id="u1")
    assert req.message == "hi"
    assert req.user_id == "u1"
```

## Coverage

**Requirements:** No coverage target enforced; no pytest-cov config detected

**Coverage Metrics (Estimated from 44 tests across 990 lines in tests/):**
- Test-to-code ratio: ~0.81 (990 test lines / ~1222 app lines)
- Core paths covered: all agent routing, guardrails blocks/reframes, tool execution, error handling
- Gaps likely in: edge cases, rare error conditions, full LLM output parsing

**Test Count by Phase:**
- Phase 1: 14 tests (health, chat schema, LLM init, 1Password)
- Phase 2: 8 tests (RAG/KnowledgeAgent)
- Phase 3: 22+ tests (agents, guardrails, tools, E2E)

## Integration Testing Strategy

**Philosophy (per TEST-STRATEGY.md):**
- Integration-first approach
- Tests exercise real FastAPI application with real agent dispatch logic
- LLM calls mocked to avoid requiring live GEMINI_API_KEY in CI
- Tests accumulated per phase; earlier files not replaced

**LLM Mocking:**
- Done via `unittest.mock.patch` at RouterAgent.classify and guardrails._llm_check
- Avoids live API keys in CI/CD
- Examples in `test_phase3.py`, `test_e2e.py`

**Database Seeding:**
- Mock database (in-memory SQLite) seeded with deterministic test users/transactions
- Seeded in `app/db/mock_db.py` with accounts (user_001, user_002, user_003)
- Re-seeded before each test via `reseed_db` fixture for isolation

**Real Components:**
- FastAPI application runs unmodified
- Agent class instantiation (KnowledgeAgent, CustomerSupportAgent, etc.)
- Tool execution (get_account_status, get_transaction_history)
- Guardrail regex checks (Stage 1)

---

*Testing analysis: 2026-04-17*
