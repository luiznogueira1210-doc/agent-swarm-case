# Test Strategy

## Philosophy

Integration-first: tests exercise the real FastAPI application with real agent dispatch logic.
LLM calls are mocked (via unittest.mock.patch) to avoid requiring a live GEMINI_API_KEY in CI.
Tests are written per phase and accumulated — earlier test files are not replaced.

## Test Files

### tests/test_phase1.py — Foundation smoke test
Covers: /health endpoint, /chat endpoint response schema, LLM initialization, 1Password integration path.
Approach: Mocks RouterAgent.classify to control dispatch without live LLM.

### tests/test_knowledge_agent.py — RAG pipeline
Covers: RAG retrieval chain, Chroma vector store integration, web search fallback tool.
Approach: Tests the KnowledgeAgent in isolation with real or mocked retrieval.

### tests/test_phase3.py — Phase 3 agents + guardrails
Covers: All 4 routing paths (Knowledge, CustomerSupport, HumanRedirect, Custom), guardrail Stage 1 regex block, guardrail Stage 2 LLM block, guardrail reframe pass-through, get_account_status tool, get_transaction_history tool, HumanRedirectAgent schema.
Approach: Mocks RouterAgent.classify and _llm_check; mock DB is re-seeded before each test.

### tests/test_e2e.py — End-to-end all agents
Covers: All 4 routing paths in one test class, guardrail block triggered by profanity in message.
Approach: Same mocking strategy as test_phase3.py but scoped as a single E2E suite.

## Coverage Table

| Scenario | Test File | Test Function |
|---|---|---|
| /health returns 200 | test_phase1.py | TestHealth::test_get_health_returns_ok |
| /chat missing fields returns 422 | test_phase1.py | TestChat::test_post_chat_missing_fields_returns_422 |
| /chat LLM failure returns 503 | test_phase1.py | TestChat::test_post_chat_llm_failure_returns_503 |
| Routes to KnowledgeAgent | test_phase3.py | test_routes_to_knowledge_agent |
| Routes to CustomerSupportAgent | test_phase3.py | test_routes_to_customer_support_agent |
| Routes to HumanRedirectAgent | test_phase3.py | test_routes_to_human_redirect_agent |
| Guardrail blocks profanity (Stage 1) | test_phase3.py | test_guardrail_blocks_profanity |
| Guardrail blocks exploit keywords (Stage 1) | test_phase3.py | test_guardrail_blocks_exploit_keywords |
| Guardrail reframes borderline message | test_phase3.py | test_guardrail_reframes_borderline_message |
| get_account_status known user | test_phase3.py | test_get_account_status_known_user |
| get_account_status unknown user | test_phase3.py | test_get_account_status_unknown_user |
| get_transaction_history known user | test_phase3.py | test_get_transaction_history_known_user |
| get_transaction_history empty | test_phase3.py | test_get_transaction_history_empty_user |
| HumanRedirectAgent handoff schema | test_phase3.py | test_human_redirect_agent_returns_handoff_schema |
| E2E: knowledge routing | test_e2e.py | TestE2E::test_knowledge_routing |
| E2E: customer support routing | test_e2e.py | TestE2E::test_customer_support_routing |
| E2E: human redirect routing | test_e2e.py | TestE2E::test_human_redirect_routing |
| E2E: guardrail block | test_e2e.py | TestE2E::test_guardrail_block |
| E2E: general/custom routing | test_e2e.py | TestE2E::test_general_routing |

## Running Tests

```bash
# All tests
pytest tests/ -v

# Single file
pytest tests/test_e2e.py -v

# Fast (skip slow integration)
pytest tests/test_phase1.py tests/test_phase3.py tests/test_e2e.py -v
```

Prerequisites: Python 3.11+, all dependencies installed (`pip install -r requirements.txt`).
No live API keys required — all LLM calls are mocked.
