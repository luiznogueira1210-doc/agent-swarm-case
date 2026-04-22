# Codebase Concerns

**Analysis Date:** 2026-04-17

## Tech Debt

**SQLite Thread Safety in Multi-Request Scenarios:**
- Issue: Both `app/db/ops_db.py` and `app/db/mock_db.py` use `check_same_thread=False` to bypass SQLite's thread-safety guards in order to share a single global connection across requests.
- Files: `app/db/ops_db.py` (line 20), `app/db/mock_db.py` (line 18)
- Impact: In high-concurrency scenarios, simultaneous writes to `ops.db` or reads from mock_db during test isolation may cause race conditions, data corruption, or "database is locked" errors.
- Fix approach: Use connection pooling (e.g., `sqlalchemy.Pool`) or per-request connection management. For mock_db, consider switching to per-test isolation instead of shared state.

**Missing Structured Logging Context:**
- Issue: Generic logging setup in `app/main.py` (line 12-15) uses basic format string without structured context (user_id, request_id, agent type). Makes production troubleshooting difficult.
- Files: `app/main.py`, all agent files (`app/agents/*.py`)
- Impact: Difficult to trace individual request flows or correlate logs across agent invocations in ops.db troubleshooting.
- Fix approach: Integrate structured logging (e.g., `python-json-logger` or `structlog`) to emit JSON logs with request context.

**LLM Error Recovery is Silent:**
- Issue: In `app/agents/router.py` (line 25-26), the RouterAgent catches all exceptions silently and defaults to `AgentType.ESCALATION` without logging details. Same pattern in `app/guardrails/guardrails.py` (line 84-86).
- Files: `app/agents/router.py`, `app/guardrails/guardrails.py`
- Impact: Silent failures mask LLM API issues (rate limits, auth failures, network errors). Operators cannot distinguish between "LLM unavailable" and "normal escalation flow".
- Fix approach: Log exception type and message at WARNING or ERROR level. Return a specific error code or flag in metadata to alert frontend.

**Credentials in Logs:**
- Issue: `app/main.py` line 33 logs full exception details with `str(exc)`. If an LLM API error contains a token or key in the message, it leaks to logs.
- Files: `app/main.py` (line 33), `app/api/chat.py` (line 114)
- Impact: Secret leakage to log files (which may be persisted or sent to external services).
- Fix approach: Sanitize exception messages before logging. Use structured exception logging that excludes sensitive fields.

**Incomplete JSON Parsing in Guardrails:**
- Issue: `app/guardrails/guardrails.py` (lines 71-74) attempts to strip markdown code fences from LLM JSON output using basic string operations. If the LLM output is malformed or doesn't follow the expected format, `json.loads()` will fail.
- Files: `app/guardrails/guardrails.py` (line 75)
- Impact: Guardrail LLM check falls back silently to "allowed" on parse error (line 85-86), potentially allowing harmful content.
- Fix approach: Use `json.JSONDecodeError` to distinguish parse errors from other exceptions. Log and fail explicitly.

**One-password API Key Fetching in Sync Context:**
- Issue: `app/core/llm.py` (line 16) uses `asyncio.run()` to fetch secrets in a blocking call within what may be an async request context.
- Files: `app/core/llm.py` (lines 12-16)
- Impact: Can block the event loop if called from async code (which it is, from `app/api/chat.py`). If multiple requests hit this simultaneously with `USE_1PASSWORD=true`, severe performance degradation.
- Fix approach: Make `_fetch_1password_key()` async and use `await` instead of `asyncio.run()`.

**Background Task Exceptions Silently Logged:**
- Issue: `app/api/chat.py` (lines 26-43) background task for ops_intelligence logs failures with `logger.warning()` instead of re-raising. Loss of observability for failed ops logging.
- Files: `app/api/chat.py`
- Impact: Ops interactions may not be logged to ops.db, but the API caller never knows. Ops dashboard will show incomplete data.
- Fix approach: Emit structured error events or use a dead-letter queue for failed ops logging.

**Mock Database Not Isolated Per Test:**
- Issue: `app/db/mock_db.py` uses a module-level singleton `_conn` that is never reset between tests.
- Files: `app/db/mock_db.py` (line 18)
- Impact: Tests that modify state (e.g., add accounts, run transactions) will leak state into subsequent tests. Test isolation is fragile.
- Fix approach: Provide a `reset_db()` or `clear_db()` function and call it in pytest fixtures. Or use in-memory isolation per test.

**Prompts Hardcoded Without Version Control:**
- Issue: System prompts for all agents are defined in `app/core/prompts.py` as plain strings. No versioning, no A/B testing capability.
- Files: `app/core/prompts.py`
- Impact: Changing a prompt affects all historical logs retroactively (confusing in ops.db analysis). No way to revert or compare prompt quality.
- Fix approach: Version prompts (e.g., KNOWLEDGE_AGENT_SYSTEM_V2) or externalizes to a config file with timestamps.

---

## Known Bugs

**Risk Agent Called Only in CustomerSupportAgent:**
- Symptoms: Risk assessment is only executed in `app/agents/customer_support_agent.py` (lines 93-96). KnowledgeAgent, HumanRedirectAgent, and custom responses bypass risk evaluation.
- Files: `app/agents/customer_support_agent.py` (lines 93-96)
- Trigger: Route any message to agents other than CUSTOMER_SUPPORT and check ops.db — many interactions will have `risk_level = NULL`.
- Workaround: Manually route to CustomerSupportAgent to trigger risk assessment.

**Escalation Keywords vs LLM Classification Mismatch:**
- Symptoms: `app/agents/customer_support_agent.py` (line 71) checks for escalation keywords (line 20-26) and immediately redirects BEFORE calling the LLM agent. But the LLM itself may also output "ESCALATE" (line 88).
- Files: `app/agents/customer_support_agent.py` (lines 20-26, 71-73, 88-90)
- Trigger: Send message with escalation keyword (e.g., "speak to human") — fast-path escalation occurs immediately. Send message without keyword but where LLM output includes "ESCALATE" — two-stage detection. Inconsistent behavior.
- Workaround: Rely on fast-path escalation only; disable keyword check.

**RAG Fallback Masking Missing Documents:**
- Symptoms: If Chroma retriever returns no results, the RAG chain in `app/rag/chain.py` still sends an empty context to the prompt. The LLM then says "I don't have specific information" even though the document might exist in the collection but with poor embedding similarity.
- Files: `app/rag/chain.py` (lines 30-31, 43-46)
- Trigger: Ask a question that matches the spirit of a document but uses different terminology.
- Workaround: Improve embedding quality or add query expansion.

**Human Redirect Payload Encoding:**
- Symptoms: `app/api/chat.py` (line 59) returns a human_redirect response as `json.dumps(dict)` wrapped in the ChatResponse. The frontend must parse nested JSON.
- Files: `app/api/chat.py` (lines 58-59, 64-65)
- Trigger: Send a message that triggers escalation and check the response structure — it's a JSON string inside a JSON object.
- Workaround: Decode on frontend; consider using a discriminated union response type.

---

## Security Considerations

**Regex-Based Content Filter is Incomplete:**
- Risk: The guardrails regex patterns in `app/guardrails/guardrails.py` (lines 28-37) are hand-curated and cannot scale to all harmful content. Adversarial users can bypass with typos, unicode variants, or novel phrases.
- Files: `app/guardrails/guardrails.py` (lines 28-37)
- Current mitigation: Stage 2 LLM check for borderline content (line 57-86), but it falls back to "allowed" on error.
- Recommendations: (1) Add unicode normalization to regex patterns. (2) Use a more robust content classification library (e.g., Perspective API). (3) Fail securely (default to "disallowed") instead of "allowed" on LLM errors.

**No Rate Limiting on Chat Endpoint:**
- Risk: The `/chat` endpoint in `app/api/chat.py` has no authentication or rate limiting. Any user can spam requests.
- Files: `app/api/chat.py` (line 71), `app/main.py` (line 40)
- Current mitigation: Implicit rate limiting via LLM API costs, but no explicit protection.
- Recommendations: (1) Add FastAPI `SlowAPI` or equivalent for rate limiting. (2) Require API key or user authentication. (3) Log and alert on suspicious patterns.

**Account Data Leakage via Error Messages:**
- Risk: `app/agents/customer_support_agent.py` (line 104) returns exception message to user: "Sorry, I encountered an error processing your request: {}". If the exception contains account data or internal state, it leaks.
- Files: `app/agents/customer_support_agent.py` (line 104)
- Current mitigation: Generic error message, but exception details are logged (which is good for debugging, bad if logs are accessible).
- Recommendations: (1) Never include raw exception in user response. (2) Use exception IDs/codes instead. (3) Ensure logs are only accessible to authorized personnel.

**LLM Input Injection Vulnerability:**
- Risk: User messages are directly passed to LLM prompts without sanitization. A user can try prompt injection to bypass guardrails or change agent behavior.
- Files: `app/agents/router.py` (line 21-22), `app/agents/knowledge_agent.py` (line 85), `app/agents/customer_support_agent.py` (line 84)
- Current mitigation: Guardrails stage 1 blocks obvious injection keywords (line 35-36 in guardrails.py), but a sophisticated attacker can bypass.
- Recommendations: (1) Use separate system prompt injection guards (e.g., XML tags to separate user input from instructions). (2) Validate user input format before passing to LLM. (3) Use function calling / structured output to limit LLM freedom.

**OnePassword Credentials Flow:**
- Risk: If `USE_1PASSWORD=true`, the API key is fetched from OnePassword and stored in `os.environ["GEMINI_API_KEY"]` at request time (line 23 in llm.py). This environment variable persists in memory for the lifetime of the process.
- Files: `app/core/llm.py` (line 23)
- Current mitigation: The key is fetched on-demand (not at startup), so only active requests trigger the fetch.
- Recommendations: (1) Never store secrets in os.environ after fetching. (2) Use context managers to hold secrets in-memory only for the duration of the LLM call. (3) Consider using OnePassword SDK's credential management directly without intermediate env vars.

---

## Performance Bottlenecks

**LLM Calls in Critical Path:**
- Problem: Every `/chat` request invokes 2-3 LLM calls (guardrails, router, agent) sequentially. At ~1-2 seconds per call, total latency is 3-6 seconds per request.
- Files: `app/api/chat.py` (lines 79, 89), `app/agents/router.py` (line 22), guardrails (line 65)
- Cause: Sequential invocation with no parallelization.
- Improvement path: (1) Parallelize guardrails + router checks using `asyncio.gather()`. (2) Cache router classification if same message repeats. (3) Use faster model for guardrails (e.g., gemini-flash).

**Chroma Embedding Latency:**
- Problem: Every KnowledgeAgent query embeds the user question via GoogleGenerativeAIEmbeddings (line 24 in retriever.py), which adds 200-500ms per request.
- Files: `app/rag/retriever.py` (lines 22-27), `app/rag/chain.py` (lines 44-46)
- Cause: No embedding caching; Chroma doesn't cache embeddings by query.
- Improvement path: (1) Cache embeddings for common queries (e.g., Redis). (2) Use a faster embedding model. (3) Pre-compute embeddings for FAQ questions.

**SQLite Write Lock Contention in ops.db:**
- Problem: Every interaction logs to ops.db sequentially (line 70 in ops_db.py). Under high load, SQLite's lock causes `run_ops_intelligence` background task to queue up.
- Files: `app/db/ops_db.py` (lines 54-70)
- Cause: Single global SQLite connection with synchronous I/O.
- Improvement path: (1) Use WAL mode in SQLite. (2) Batch writes to ops.db. (3) Migrate to PostgreSQL for concurrent writes.

**Risk Agent Calls Unoptimized Database Lookups:**
- Problem: `app/agents/customer_support_agent.py` (lines 93-94) calls `get_account_status.func()` and `get_transaction_history.func()` separately. Both run SQL queries.
- Files: `app/agents/customer_support_agent.py` (lines 93-94)
- Cause: No query batching or caching.
- Improvement path: (1) Combine account + transaction fetch into single query. (2) Cache account status for TTL (5 minutes). (3) Use database connection pooling.

**Guardrails LLM Check on Every Request:**
- Problem: Stage 2 guardrails LLM check (line 65 in guardrails.py) runs on every single message, even benign ones.
- Files: `app/guardrails/guardrails.py` (lines 89-106)
- Cause: No heuristic to skip LLM check for obviously safe messages.
- Improvement path: (1) Only invoke LLM check if Stage 1 regex is inconclusive (already done, but logs show it runs anyway). (2) Add length/content heuristics to skip LLM for very short or obviously safe messages.

---

## Fragile Areas

**Customer Support Agent Tool-Calling Dependency:**
- Files: `app/agents/customer_support_agent.py` (lines 82-84)
- Why fragile: The agent relies on LLM tool-calling (`create_tool_calling_agent`) to decide whether to invoke `get_account_status` or `get_transaction_history`. If the LLM fails to call tools or misinterprets the request, the agent returns a generic response without looking up data.
- Safe modification: (1) Add explicit tool invocation fallback (if no tools called, force a default lookup). (2) Test extensively with various user messages to ensure tool calls work.
- Test coverage: Test file `tests/test_phase2.py` mocks the tool calls; real integration tests are limited.

**Router Agent Fallback to Escalation:**
- Files: `app/agents/router.py` (lines 24-26)
- Why fragile: On any LLM error, the router silently defaults to escalation without alerting operators. A sustained LLM outage would escalate all conversations to humans undetected.
- Safe modification: (1) Log the exception type at ERROR level. (2) Return a specific "LLM_UNAVAILABLE" agent type to frontend. (3) Add health check endpoint.
- Test coverage: No test for LLM error path.

**Guardrails LLM Fallback:**
- Files: `app/guardrails/guardrails.py` (lines 84-86)
- Why fragile: On guardrails LLM error, the system defaults to "allowed" (permissive). A guardrails LLM outage would disable content filtering.
- Safe modification: (1) Fail securely (default to "blocked" instead). (2) Cache guardrails decisions for similar messages. (3) Add alerting on guardrails LLM failures.
- Test coverage: No explicit test for guardrails LLM error path.

**RAG Chain String Concatenation:**
- Files: `app/rag/chain.py` (lines 30-31)
- Why fragile: The `_format_docs()` function joins documents with `"\n\n"`. If a document is very long, the prompt becomes huge. No truncation or prioritization.
- Safe modification: (1) Implement token counting before passing to LLM. (2) Truncate long documents. (3) Rank documents by relevance score.
- Test coverage: No test for very long document handling.

**Background Task Silently Fails:**
- Files: `app/api/chat.py` (lines 26-43)
- Why fragile: The `run_ops_intelligence()` background task logs failures with `logger.warning()` but never re-raises. A systematic failure (e.g., ops.db locked for 10 minutes) will go unnoticed.
- Safe modification: (1) Implement health check for ops.db availability. (2) Use a task queue (e.g., Celery) with retry logic. (3) Emit structured error events.
- Test coverage: No test for background task failure.

---

## Scaling Limits

**SQLite Not Suitable for Production Load:**
- Current capacity: Mock_db (in-memory) can handle 1000s of rows without issue. ops.db (file-based) suitable for ~100K interactions before query latency degrades.
- Limit: File I/O and lock contention become severe at >100K interactions or >10 concurrent writers.
- Scaling path: Migrate ops.db to PostgreSQL or similar. Add connection pooling and query optimization.

**No Caching Layer for LLM Responses:**
- Current capacity: Each unique prompt generates a new LLM call (~2 seconds). Can serve ~30 requests/minute (assuming sequential LLM calls).
- Limit: Peak load of 100 requests/minute will cause request queue to grow unbounded.
- Scaling path: Add Redis-based prompt caching. Implement LLM response batching.

**Chroma Vector Store Size:**
- Current capacity: Chroma in-memory collection supports 10K-100K documents. On-disk (persistent) supports 100K-1M.
- Limit: Query latency increases linearly with collection size. No sharding or partitioning.
- Scaling path: Partition Chroma collection by product category. Use a dedicated vector DB (Pinecone, Weaviate) for 1M+ documents.

**Single-Process Uvicorn:**
- Current capacity: Default uvicorn configuration (1 worker). Can handle ~50-100 concurrent requests before queuing.
- Limit: No horizontal scaling. All requests compete for a single Python GIL.
- Scaling path: Run multiple uvicorn workers (via `--workers N`). Use a reverse proxy (nginx) for load balancing.

---

## Dependencies at Risk

**langchain-classic Deprecated:**
- Risk: The codebase imports from `langchain_classic` (see `app/agents/customer_support_agent.py` line 10, `app/agents/knowledge_agent.py` line 17). This package is deprecated in favor of `langchain >= 0.1.0`.
- Impact: Future versions of LangChain may drop compatibility. Bug fixes and new features won't be backported.
- Migration plan: (1) Update to LangChain 0.1.0+ APIs (AgentExecutor, create_tool_calling_agent are available). (2) Test thoroughly. (3) Remove langchain-classic from requirements.txt.

**Google Generative AI API Dependency:**
- Risk: All LLM calls depend on Google's Gemini API (gemini-2.0-flash by default). No fallback to other providers.
- Impact: If Gemini API has an outage, the entire application is down. Price increases are forced.
- Migration plan: (1) Add support for fallback providers (e.g., OpenAI, Anthropic). (2) Implement provider abstraction layer. (3) Add circuit breaker for API failures.

**Tavily Search API:**
- Risk: KnowledgeAgent uses TavilySearchResults as a web search tool (line 52 in knowledge_agent.py). If Tavily API is unavailable, web_search tool fails.
- Impact: Knowledge Agent can only use RAG (Chroma); web fallback is broken.
- Migration plan: (1) Make web search optional (disable if API key is missing). (2) Add alternative search provider. (3) Cache common web search results.

**OnePassword SDK:**
- Risk: If `USE_1PASSWORD=true`, the application depends on OnePassword CLI and SDK. If OnePassword is down or credentials are invalid, the app cannot start.
- Impact: Production deployment blocked if OnePassword is misconfigured.
- Migration plan: (1) Fall back to environment variables if OnePassword fails. (2) Cache secrets locally (with TTL) as fallback. (3) Use AWS Secrets Manager or similar as primary.

---

## Missing Critical Features

**No Input Validation:**
- Problem: User messages are not validated for length, encoding, or format before being passed to LLMs.
- Blocks: Cannot prevent prompt injection or DOS via extremely long messages.
- Recommendation: Add Pydantic validators in `app/schemas/chat.py` to validate message length and content type.

**No Audit Logging:**
- Problem: No record of which agent was called, by whom, and what the response was (beyond ops.db).
- Blocks: Cannot comply with regulatory requirements (e.g., LGPD in Brazil) for data access tracking.
- Recommendation: Implement comprehensive audit log with user consent tracking.

**No Configuration Management:**
- Problem: Hardcoded thresholds (e.g., risk_level classification in RiskAgent, escalation keywords in CustomerSupportAgent).
- Blocks: Cannot A/B test different escalation thresholds without redeployment.
- Recommendation: Externalizes configuration to a config service or feature flag system (e.g., LaunchDarkly).

**No Monitoring/Alerting:**
- Problem: No alerts for LLM API errors, database failures, or unusual patterns.
- Blocks: Operators only notice issues when users report them.
- Recommendation: Integrate with monitoring system (e.g., Datadog, New Relic). Add alerts for error rates, latency, and resource usage.

**No User Feedback Loop:**
- Problem: No way for users to rate agent responses or flag incorrect information.
- Blocks: Cannot improve agent quality or catch systematic failures.
- Recommendation: Add feedback endpoint to capture user satisfaction and correction signals.

---

## Test Coverage Gaps

**Router Agent LLM Failure Path:**
- What's not tested: What happens when `RouterAgent.classify()` LLM call fails (network error, auth error, timeout).
- Files: `app/agents/router.py` (lines 25-26)
- Risk: Silent fallback to escalation masks systematic LLM outages.
- Priority: High

**Guardrails LLM Failure Path:**
- What's not tested: What happens when guardrails Stage 2 LLM check fails.
- Files: `app/guardrails/guardrails.py` (lines 84-86)
- Risk: Defaults to "allowed", disabling content filtering during LLM outages.
- Priority: High

**Background Task Failure in `run_ops_intelligence`:**
- What's not tested: Failure of ops.db writes or OpsIntelligenceAgent LLM call.
- Files: `app/api/chat.py` (lines 26-43)
- Risk: Ops dashboard shows incomplete or missing data.
- Priority: Medium

**Concurrent Request Isolation:**
- What's not tested: Multiple simultaneous `/chat` requests. Race conditions in ops.db writes or mock_db reads.
- Files: `app/db/ops_db.py`, `app/db/mock_db.py`
- Risk: Data corruption or lost logs under load.
- Priority: High

**Very Long Documents in RAG:**
- What's not tested: What happens when Chroma retrieves a very long document (10K+ tokens).
- Files: `app/rag/chain.py`
- Risk: LLM prompt exceeds token limit or response becomes incoherent.
- Priority: Medium

**Tool-Calling Fallback in CustomerSupportAgent:**
- What's not tested: What happens if LLM fails to call `get_account_status` or `get_transaction_history` tools.
- Files: `app/agents/customer_support_agent.py` (lines 82-84)
- Risk: Agent returns generic response without looking up account data.
- Priority: Medium

**Empty Chroma Collection at Startup:**
- What's not tested: What happens if Chroma collection is empty and ingest fails silently.
- Files: `app/core/startup.py` (lines 58-61)
- Risk: KnowledgeAgent has no documents to retrieve; all web_search requests.
- Priority: Low (startup logs warning but does not fail)

---

*Concerns audit: 2026-04-17*
