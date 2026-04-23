# SUBMISSION_REVIEW.md
Pre-submission audit — April 2026

---

## Section 1 — Case Spec Compliance

| # | Requirement | Status | Notes |
|---|-------------|--------|-------|
| 1 | Router Agent — classifies messages, routes to specialists | DONE | Rule-based regex fast-path + Gemini LLM fallback. Four output types: KNOWLEDGE, CUSTOMER_SUPPORT, ESCALATION, CUSTOM. Well-structured with clear separation. |
| 2 | Knowledge Agent — RAG over InfinitePay URLs + web search fallback | DONE | Chroma + LangChain LCEL chain for RAG; Tavily as web-search fallback. 18 URLs ingested. Auto-ingest guard on startup. |
| 3 | Customer Support Agent — at least 2 tools | PARTIAL | The agent has two data-retrieval functions (`_get_account_status`, `_get_transaction_history`) but they are **private helper functions**, not LangChain `Tool` objects. The agent no longer uses `AgentExecutor` or tool-calling; it injects data directly into the prompt. The spec says "at least 2 tools" — an evaluator checking the code will see no `@tool` decorators and no `AgentExecutor`, which weakens this requirement. The CUSTOMER_SUPPORT_SYSTEM_PROMPT still refers to `get_account_status` and `get_transaction_history` as tools (lines 67-71), creating a misleading mismatch. |
| 4 | Clear agent communication mechanism defined | DONE | `_dispatch()` in `app/api/chat.py` is the central routing hub. Background task pattern for ops intelligence is clearly documented. README architecture diagram is accurate. |
| 5 | POST /chat endpoint accepting {message, user_id} | DONE | `ChatRequest` Pydantic model with `message` and `user_id` fields. Returns 422 on missing fields. |
| 6 | Meaningful JSON response from endpoint | DONE | `ChatResponse` returns `agent_used`, `response`, and `metadata` dict (with `risk_level`, `signals`, `reasoning` when Risk Agent runs). |
| 7 | Dockerfile provided | DONE | Present. Minor issue: `apt-get install curl` runs after `COPY . .`, meaning package installation happens after the code copy — suboptimal layer ordering but functional. |
| 8 | docker-compose.yml provided | PARTIAL | Present and functional, but **missing AUTH-related env vars** (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ALLOWED_EMAILS`, `SESSION_SECRET_KEY`, `DISABLE_AUTH`). A reviewer running `docker-compose up` with `.env.example` copied as `.env` will get the app, but only because `DISABLE_AUTH=true` is set in `.env.example` by default. The compose file itself does not document or pass through auth vars. |
| 9 | Testing strategy documented | DONE | README has a full test table. 11 test suites listed with purpose. `pytest -m live` for live API tests. |
| 10 | README with all required sections | DONE | All five required sections present: build/run instructions, architecture + agent workflow, LLM tool usage, test instructions, RAG pipeline description. Architecture mermaid diagram is accurate. |
| 11 | (Bonus) Fourth distinct custom agent | DONE | `HumanRedirectAgent` is the 4th agent. Deterministic, no LLM call. However, `RiskAgent` and `OperationsIntelligenceAgent` are also effectively additional agents, making the total 6. |
| 12 | (Bonus) Guardrails implementation | DONE | Three-stage pipeline: regex blocklist → benign fast-pass → Gemini LLM. Handles profanity, SQL injection, prompt injection, AML probes. Reframe path implemented. |
| 13 | (Bonus) Human redirect mechanism | DONE | `HumanRedirectAgent` returns a structured string response. Triggered by explicit escalation keywords, severe frustration, or HIGH risk assessment from `RiskAgent`. |

---

## Section 2 — Code Quality Issues

### `app/agents/customer_support_agent.py`

**Broken tool contract (HIGH severity).** The implementation was refactored from a tool-calling `AgentExecutor` pattern to a direct prompt-injection pattern, but was not cleaned up completely:

- The `CUSTOMER_SUPPORT_SYSTEM_PROMPT` in `app/core/prompts.py` (lines 67–71) still describes `get_account_status` and `get_transaction_history` as tools with function signatures. This is a lie — they do not exist as tools at runtime. An evaluator reading the prompt will expect tool-calling behavior.
- `_get_account_status` returns either a `dict` or a `str` (the `"Account not found for user_id: ..."` string), which is a type inconsistency. The caller at line 99 assigns it to `account_data` and then at line 148 calls `assessment.risk_level`, assuming `account_data` is always a dict.
- The `_TOOL_LEAK_RE` regex at line 40–43 exists to strip leaked tool-call syntax from the LLM output — this is dead code now that there is no tool-calling agent. It leaks the old implementation.

### `app/agents/human_redirect_agent.py`

**Return type mismatch (HIGH severity).** `HumanRedirectAgent.run()` returns a plain `str`, but:
- `test_phase2.py`, `test_phase3.py`, `test_risk_agent.py`, and `test_adversarial.py` all treat its return value as a `dict` with `result["type"]`, `result["user_id"]`, `result["risk_context"]`, etc.
- `app/api/chat.py` at line 61 checks `if isinstance(result, dict)` to detect when `CustomerSupportAgent` has delegated to `HumanRedirectAgent` — but since `HumanRedirectAgent.run()` now returns a string, this branch is never taken.
- `test_e2e.py::test_human_redirect_routing` does `json.loads(body["response"])` and asserts `handoff["type"] == "human_handoff"` — this fails at runtime because the response is not JSON.

### `app/core/llm.py`

**`thinking_budget=512` on Gemini (LOW severity).** `thinking_budget` is a Gemini 2.5-series parameter for extended thinking mode. Passing it to `gemini-2.0-flash` (the docker-compose default) will either be silently ignored or cause an API error. The `.env.example` default is `gemini-2.5-flash-lite`, which may support it, but it is undocumented and creates a subtle environment-dependent behavior difference.

### `scripts/ingest.py`

**Embedding model name inconsistency.** `scripts/ingest.py` uses `models/embedding-001` (line 99), `app/rag/retriever.py` uses `models/gemini-embedding-001` (line 19), and `app/core/startup.py` uses `models/text-embedding-004` (line 33). Three different model strings for what should be one canonical embedding model. `retriever.py` constant `EMBEDDING_MODEL` is `"models/gemini-embedding-001"` but tests assert it equals `"models/text-embedding-004"` — test fails.

### `docker-compose.yml`

**Missing auth env vars.** Auth-related variables (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ALLOWED_EMAILS`, `SESSION_SECRET_KEY`, `DISABLE_AUTH`) are absent from the `environment` block. They are only available if the operator copies `.env.example` to `.env` AND the `env_file` directive picks them up. For a reviewer doing a clean `docker-compose up` with manually set env vars rather than a `.env` file, auth will silently fail or the default insecure session key (`dev-secret-change-in-production`) will be used.

### `app/core/startup.py`

**Wrong embedding model at startup.** Uses `models/text-embedding-004` (line 33), different from what `retriever.py` uses for query-time embedding (`models/gemini-embedding-001`). If startup triggers ingestion using `text-embedding-004` and the retriever uses `gemini-embedding-001` for queries, the embeddings will be from different models — semantic search will silently produce garbage results. This is a functional RAG bug.

### `tests/` (multiple files)

**19 out of 70 tests fail (`pytest` run, no live keys needed).** Confirmed failures:

- `test_e2e.py`: `test_customer_support_routing` — patches `AgentExecutor.invoke` which no longer exists in `customer_support_agent`; `test_human_redirect_routing` — `json.loads()` fails because response is a string, not JSON.
- `test_knowledge_agent.py`: `test_ingest_constants` asserts `len(URLS) == 8` but there are 18 URLs; `test_retriever_config` asserts `EMBEDDING_MODEL == "models/text-embedding-004"` but it is `"models/gemini-embedding-001"`.
- `test_knowledge_agent.py::test_knowledge_agent_run_uses_rag` — sets `agent._executor` which is not a public attribute of `KnowledgeAgent` (executor is in `_get_executor()` via `lru_cache`).
- `test_phase2.py` (all 4) — patches `AgentExecutor.invoke` and asserts `HumanRedirectAgent.run()` returns a dict.
- `test_phase3.py` — imports `get_account_status` and `get_transaction_history` as public tool objects (they are private functions); asserts `HumanRedirectAgent.run()` returns a dict.
- `test_risk_agent.py`: `test_high_risk_triggers_human_redirect` and `test_medium_risk_passthrough` — patch `AgentExecutor.invoke` which does not exist in the refactored module.

### `app/core/prompts.py` — `CUSTOMER_SUPPORT_SYSTEM_PROMPT`

The prompt describes tools that no longer exist at runtime. An evaluator may flag this as a gap between documentation and implementation.

---

## Section 3 — Missing or Weak Items

### A) Code Gaps

1. **`HumanRedirectAgent.run()` does not return the structured JSON dict** that all tests and the e2e test expect. The function returns a plain bilingual string. It was at some point returning a dict (tests were written to that interface) but was changed without updating tests. The `_extract_reason()` method builds a reason string that is never included in any structured payload.

2. **Customer Support Agent tools are not real LangChain tools.** The spec says "at least 2 tools." The current implementation is prompt-injection, not tool-calling. For a rigorous evaluator, this is a requirement miss. The `CUSTOMER_SUPPORT_SYSTEM_PROMPT` falsely describes them as tools, worsening the impression.

3. **`ops.db` is committed to the repository** (shown in `git status` as `MM ops.db`). This means demo data from local runs ships with the submission. An evaluator cloning the repo and running `pytest` or the app will see pre-existing data in the ops dashboard — this undermines reproducibility and could include test noise or personal usage patterns.

4. **Startup embedding model mismatch** (see Section 2). Auto-ingest at startup uses a different model string than the retriever uses for queries. If ingestion runs via startup (fresh container), the RAG system will be silently broken.

5. **`results.js` committed to repo** (`git status` shows `MM results.js`). This is likely prompt eval output, not source code. Should be in `.gitignore`.

6. **No `langchain-tavily` in `requirements.txt`**. `knowledge_agent.py` imports `from langchain_tavily import TavilySearch` but `requirements.txt` only has `tavily-python`. This import will fail in a clean environment unless `langchain-tavily` is installed as a transitive dependency (it may be, but it should be explicit).

7. **`connectors/onepassword_connector.py`** is referenced in `app/core/llm.py` but is not present in the reviewed file tree and not in `requirements.txt` explicitly. The `onepassword-sdk` package is listed, but the connector module path is a custom local module. If the directory is not included in the Docker image, the app will fail to import on startup even with `USE_1PASSWORD=false` because the import is at module level (line 6 of `llm.py`).

### B) Non-Code Gaps

1. **README states 18 URLs ingested but `test_knowledge_agent.py` asserts 8**. The test hardcodes `assert len(URLS) == 8` — clearly written when the list was shorter and never updated. A reviewer running `pytest` will see this fail and question the README accuracy.

2. **No `.gitignore` visible for `ops.db` and `results.js`**. These runtime artifacts are tracked in git and show as modified. They should be excluded.

3. **docker-compose.yml has no `DISABLE_AUTH` variable** — a reviewer doing `docker-compose up` will hit the OAuth flow if they do not copy `.env.example` exactly. The README says to copy `.env.example` to `.env`, but this is easy to miss.

4. **Frontend build is pre-compiled and committed** (`app/static/assets/index-DypZU2II.js` is untracked per git status, and the old bundle `index-QPs8w9JJ.js` is deleted). The `frontend/node_modules` changes are also tracked. A reviewer cannot tell if the static build is in sync with `frontend/src`. There is no `npm run build` step in the Dockerfile.

5. **No `pytest.ini` or `pyproject.toml`** defining the `live` marker. Running `pytest` without `-m "not live"` will attempt to collect the `test_adversarial.py` live tests, which require real API keys. Evaluators running bare `pytest` will see those tests either error or skip without a clear message.

6. **`app/core/prompts.py` RAG system prompt is duplicated.** `RAG_SYSTEM_PROMPT` exists in `app/rag/chain.py` (lines 19–25) AND the `KNOWLEDGE_AGENT_SYSTEM` in `app/core/prompts.py` is separately defined. The RAG chain uses its own local prompt, not the centralized one. This inconsistency is not wrong but is messy.

---

## Section 4 — Priority List

Ordered by evaluator impact, highest first.

| # | Item | Why it matters to the evaluator | Effort |
|---|------|---------------------------------|--------|
| 1 | **19 tests failing — fix `HumanRedirectAgent.run()` return type** | An evaluator running `pytest` will see 19 failures immediately. This is the single highest-impact fix. `HumanRedirectAgent.run()` must return a dict `{"type": "human_handoff", "user_id": ..., "reason": ..., "original_message": ..., "risk_context": ...}` and the callers in `chat.py` and `customer_support_agent.py` updated to match (the `json.dumps()` in `_dispatch` at line 61 must work). The test contracts are already written — the implementation needs to match them. | S |
| 2 | **Fix test mocks for `CustomerSupportAgent`** — remove `AgentExecutor.invoke` patches | `test_e2e.py`, `test_phase2.py`, `test_phase3.py`, `test_risk_agent.py` all patch `AgentExecutor.invoke` which no longer exists in the module. Replace with patches on `app.core.llm.get_llm` or `app.agents.customer_support_agent.get_llm` to mock the `llm.invoke()` call. | S |
| 3 | **Fix `CustomerSupportAgent` tool contract** — expose `get_account_status` and `get_transaction_history` as proper LangChain `@tool` functions, or update the system prompt to remove tool references | The spec requires "at least 2 tools." The current implementation is prompt-injection, which is fine architecturally but the system prompt falsely describes tools. Either: (a) expose the functions as public LangChain `Tool` objects and add them to the prompt context for real tool-calling, or (b) rewrite the system prompt to accurately describe the pattern used. Option (a) is better for spec compliance. | M |
| 4 | **Unify embedding model name** across `scripts/ingest.py`, `app/rag/retriever.py`, and `app/core/startup.py` | Three different strings for the same model causes silent RAG failures if startup ingestion runs with a different model than the retriever uses for queries. Pick one (`models/text-embedding-004` is the current Google canonical name) and use it everywhere. Also update the test assertion in `test_knowledge_agent.py::test_retriever_config`. | S |
| 5 | **Fix `test_knowledge_agent.py::test_ingest_constants`** — update `assert len(URLS) == 8` to `== 18` | Single-line fix. A reviewer running `pytest` sees this fail immediately. | S |
| 6 | **Remove or gitignore `ops.db` and `results.js`** | `ops.db` ships with pre-existing data. An evaluator cloning the repo will see a pre-populated dashboard on first run, which looks like a rigged demo and breaks reproducibility. Add both to `.gitignore` and delete them from the tracked tree. | S |
| 7 | **Add `DISABLE_AUTH=true` to `docker-compose.yml` environment block** | Without this, a reviewer doing `docker-compose up` with manually provided env vars (not `.env` file) hits OAuth on first request. This is a silent failure mode. | S |
| 8 | **Fix startup ingest to use the same embedding model as the retriever** | `app/core/startup.py` uses `models/text-embedding-004`; `app/rag/retriever.py` uses `models/gemini-embedding-001`. If startup auto-ingest runs (fresh container, no volume), the vector store will contain embeddings incompatible with query-time embeddings. This silently breaks the RAG pipeline for the most common demo scenario. | S |
| 9 | **Add `langchain-tavily` to `requirements.txt` explicitly** | `knowledge_agent.py` imports it by name. An evaluator building a clean Docker image may not get it as a transitive dep depending on package versions. | S |
| 10 | **Verify or bundle `connectors/onepassword_connector.py`** | `app/core/llm.py` imports from `connectors.onepassword_connector` at module level. If this file is not in the repo or Docker image, the entire app fails to start even with `USE_1PASSWORD=false`. Confirm it exists, or guard the import. | M |
| 11 | **Add `pytest.ini` with `markers = live: ...`** to prevent warnings and clarify test invocation | Evaluators running bare `pytest` see marker warnings. A `pytest.ini` with `addopts = -m "not live"` ensures the default run is safe without API keys. | S |
| 12 | **Rewrite `test_knowledge_agent.py::test_knowledge_agent_run_uses_rag`** — access pattern is wrong | The test does `agent._executor = mock_executor` but `KnowledgeAgent` uses a module-level `lru_cache` function `_get_executor()`, not an instance attribute. Mock `_get_executor` at module level instead. | S |
