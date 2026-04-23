# Buzz — InfinitePay Support Assistant

## Overview

Buzz is a multi-agent customer support system built for InfinitePay using FastAPI, LangChain, and Google Gemini. Incoming messages pass through a three-stage content guardrail, are classified by a hybrid rule+LLM router with confidence scoring, and dispatched to one of four specialized agents — a RAG-backed knowledge agent, a customer support agent with account and transaction tools, a deterministic human escalation agent, or a scope-refusal handler. Every interaction is logged asynchronously to an ops database and surfaced through a React analytics dashboard. A single Docker image runs the full stack.

---

## Architecture

```mermaid
flowchart TD
    A[POST /chat] --> B[Auth\nrequire_auth]
    B --> C[Input Guardrails\nStage 1: Regex\nStage 1b: Benign fast-pass\nStage 2: Gemini LLM]
    C -->|blocked| D[403 Response]
    C -->|allowed / reframed| E[Router Agent\n7 regex rules + Gemini fallback\nConfidence score — low confidence → ESCALATION]
    E -->|KNOWLEDGE| F[Knowledge Agent\nMulti-query expansion\nHybrid retrieval vector+BM25\nRelevance threshold\nCRAG self-evaluation\nTavily fallback]
    E -->|CUSTOMER_SUPPORT| G[Customer Support Agent\nget_account_status\nget_transaction_history\nget_plan_rates\nget_plan_upgrade_info\nget_user_memory\nParallel RiskAgent]
    E -->|ESCALATION| H[Human Redirect Agent\nDeterministic — zero LLM\nStructured handoff payload]
    E -->|CUSTOM| I[Scope Refusal\nStatic response]
    F & G & H & I --> J[Output Guardrails\nGrounding + safety check]
    J --> K[HTTP 200 Response]
    K --> L[BackgroundTask\nOps Intelligence Agent\nUser memory update]
    L --> M[(ops.db\ninteraction_logs\nuser_memory\nescalations)]
    M --> N[GET /ops/insights\nGET /ops/escalations\nGET /ops/briefing]
```

### Layers

| Layer | Location | Responsibility |
|-------|----------|----------------|
| API | `app/api/chat.py`, `app/api/ops.py` | HTTP contract, request validation, response assembly |
| Auth | `app/api/auth.py`, `app/core/auth_middleware.py` | Google OAuth 2.0, session middleware, `require_auth` dependency |
| Input Guardrails | `app/guardrails/guardrails.py` | Three-stage content moderation before routing |
| Router | `app/agents/router.py` | 7 regex fast-paths + Gemini fallback with confidence score |
| Agents | `app/agents/` | Knowledge, CustomerSupport, Risk, HumanRedirect, OpsIntelligence, OpsAnalyst |
| Output Guardrails | `app/guardrails/guardrails.py` | Response grounding + safety check before user sees it |
| RAG | `app/rag/retriever.py`, `app/rag/chain.py` | Hybrid retrieval + multi-query + CRAG |
| Data | `app/db/mock_db.py`, `app/db/ops_db.py` | File-backed mock accounts + persistent ops logs |
| LLM | `app/core/llm.py` | Provider factory (Gemini / Groq / Vertex) |
| Frontend | `frontend/` → `app/static/` | React + Vite SPA served as static files |

### Message Flow

1. `POST /chat` → `require_auth` validates session
2. **Input guardrails**: regex → benign fast-pass → Gemini LLM semantic check
3. **Router**: 7 compiled regex rules (zero LLM cost for ~50% of traffic) → Gemini fallback with confidence score → low confidence defaults to ESCALATION
4. **Agent dispatch**: specialized agent `.run()` with message + user_id + conversation history
5. **Output guardrails**: response checked for grounding and safety before returning
6. **Background**: OpsIntelligenceAgent classifies + logs, user memory updated — never blocks response
7. **Response**: `agent_used` + `response` + `metadata` (risk signals, router confidence, sources)

---

## Agents

### Router Agent (`app/agents/router.py`)
Seven compiled regex fast-paths handle predictable patterns at zero LLM cost. Ambiguous messages fall back to Gemini at `temperature=0.0` with structured output returning `agent_type`, `confidence` (0.0–1.0), and `reasoning`. Confidence below 0.7 defaults to ESCALATION rather than routing incorrectly.

### Knowledge Agent (`app/agents/knowledge_agent.py`)
LangChain tool-calling agent with two tools:
- **`rag_search`** — full RAG pipeline (see RAG section below) with CRAG self-evaluation
- **`web_search`** — Tavily API (max 3 results) as automatic fallback when RAG returns `NO_RESULTS`

Runs with `max_iterations=5`. Responds in the user's language.

### Customer Support Agent (`app/agents/customer_support_agent.py`)
LangChain tool-calling agent with five tools:
- **`get_account_status`** — plan, status, balance, `monthly_revenue_brl`, `suspension_reason`
- **`get_transaction_history`** — up to 6 recent transactions with merchant names and types
- **`get_plan_rates`** — specific debit/credit/pix rates for the user's current plan tier
- **`get_plan_upgrade_info`** — full plan comparison table for upgrade/eligibility questions
- **`get_user_memory`** — summary of previous interactions for personalisation

Tool usage is mandated by the system prompt: `get_account_status` is always called first. Plan rates are always looked up via tool, never answered from memory. Upsell logic is data-driven: `monthly_revenue_brl` is compared against tier thresholds and the agent names the exact rate improvement.

Runs `RiskAgent` concurrently via `ThreadPoolExecutor`. HIGH risk → delegates to `HumanRedirectAgent`.

### Risk Agent (`app/agents/risk_agent.py`)
Produces a structured `RiskAssessment` Pydantic model via `with_structured_output()`: `risk_level` (LOW/MEDIUM/HIGH), `signals`, `reasoning`, `recommended_action`, `human_briefing`. Signals: suspended status, sequential large debits, estorno patterns, chargebacks, high-frequency transactions.

The risk evaluation (LLM) is decoupled from the escalation decision (code) — `CustomerSupportAgent` makes the routing call based on the structured result. An LLM never decides whether to escalate.

### Human Redirect Agent (`app/agents/human_redirect_agent.py`)
Deterministic — zero LLM calls. Returns a structured JSON handoff payload. Triggered by explicit escalation intent, HIGH risk assessment, or low router confidence. Logs to the escalations table with contact count tracking.

### Operations Intelligence Agent (`app/agents/ops_intelligence_agent.py`)
Runs as a `BackgroundTask` after every response. Produces structured `OpsClassification` and persists to `ops.db`. Also triggers user memory update. Failures are logged and ignored — never blocks the HTTP response.

---

## RAG Pipeline

### Data Sources
18 InfinitePay product pages ingested at startup. 186 documents in the `infinitepay_docs` Chroma collection after enrichment.

### Ingestion (`scripts/ingest.py`)
1. Scrapes each URL with BeautifulSoup4, extracts `<title>` tag
2. Generates a 2-3 sentence LLM summary of each page
3. Splits with `RecursiveCharacterTextSplitter` (chunk_size=1000, overlap=200)
4. Prepends each chunk with context header: `[Fonte: {url} | {page_summary}]`
5. Stores enriched chunks with metadata (`source`, `page_title`, `chunk_index`)
6. Embeds with `GoogleGenerativeAIEmbeddings` (`models/gemini-embedding-001`)
7. Persists to `chroma_db/` + serializes BM25 index to `chroma_db/bm25_index.pkl`

### Retrieval Stack (`app/rag/retriever.py`, `app/rag/chain.py`)

```
User question
    → LLM generates 3 query variations (MultiQueryRetriever)
    → Each variation hits EnsembleRetriever (60% vector + 40% BM25)
    → Results merged and deduplicated (hash of first 100 chars)
    → Relevance threshold filter (score < 0.45 dropped)
    → Formatted with source citations
    → LLM generates answer
    → CRAG self-evaluation (grounded? responsive?)
    → If UNGROUNDED+UNRESPONSIVE → NO_RESULTS → Tavily fallback
    → RAGResult(answer, context, sources) returned
```

### CRAG Self-Evaluation
After generating a response, the agent evaluates it against the actual retrieved context — not the response itself. Returns `grounded` (uses only retrieved content) and `responsive` (actually answers the question). Ungrounded + unresponsive triggers web search fallback. Results logged for monitoring.

### Startup Guard (`app/core/startup.py`)
Checks Chroma collection count on startup. If empty, triggers full ingestion automatically (~60s with enrichment). Non-fatal: app starts even if ingestion fails.

---

## Guardrails

### Input Guardrails
Three-stage pipeline before every message reaches the router:

| Stage | Method | Coverage | LLM cost |
|-------|--------|----------|----------|
| Stage 1 | Regex blocklist | Profanity, SQL injection, prompt injection, explicit harmful intent | Zero |
| Stage 1b | Benign fast-pass | Common safe patterns skip Stage 2 (~90% of traffic) | Zero |
| Stage 2 | Gemini LLM | Borderline content — `allowed`, `disallowed`, or `reframe` | One call |

**Reframe**: borderline messages rephrased into neutral equivalents, intent preserved.

### Output Guardrails
Every agent response is reviewed before reaching the user. Flags: cross-user data leakage, legal obligation statements, financial promises, hallucinated product information. Flagged responses are either sanitized or replaced with a safe fallback. Failures pass through permissively with a warning log.

---

## Mock Data

In-memory SQLite seeded at startup. File-backed (`mock.db`) so state persists across container restarts. Migration guard prevents re-seeding if data already exists.

### Plan Tiers

| Plan | Min. Monthly Revenue | PIX | Débito | Crédito 1x | Crédito 12x |
|------|---------------------|-----|--------|------------|-------------|
| starter | R$0 | 0% | 1,47% | 3,19% | 11,49% |
| basic | R$10.000 | 0% | 1,09% | 2,99% | 10,49% |
| pro | R$50.000 | 0% | 0,89% | 2,79% | 9,49% |
| premium | R$100.000 | 0% | 0,75% | 2,69% | 8,99% |

No monthly fee on any plan. Rates based on InfinitePay's publicly advertised pricing floors.

### Test Users

| user_id | Name | Plan | Status | Balance | Monthly Revenue | Risk Profile |
|---------|------|------|--------|---------|-----------------|--------------|
| `user_001` | Alice Souza | pro | active | R$5.000 | R$72.000 | LOW — boutique, normal activity |
| `user_002` | João Martins | basic | active | R$2.000 | R$15.000 | LOW — small food business |
| `user_003` | Carla Mendes | pro | **suspended** | R$0 | R$85.000 | **HIGH** — sequential large debits + estorno within 24h |
| `user_004` | Pedro Costa | basic | active | R$3.200 | R$8.000 | MEDIUM — 2 chargebacks on record |
| `user_005` | Ana Lima | starter | active | R$800 | R$3.000 | MEDIUM — 8 PIX transactions in 2 hours |
| `user_006` | Rafael Silva | premium | active | R$18.000 | R$150.000 | LOW — high-volume electronics store |
| `user_007` | Beatriz Rocha | starter | active | R$0 | R$0 | NONE — prospect, no transactions yet |

**Demo paths:**
- `user_001` → normal support: balance, rates, transaction history, multi-turn context
- `user_003` → HIGH risk path: suspension reason, human redirect
- `user_007` → prospect path: starter plan explanation, upgrade path upsell

### Why mock data

The mock database creates a fully deterministic environment where every user's risk profile, transaction history, and plan tier produces predictable agent behavior. This makes the test suite reliable and the demo reproducible. In production this layer would be replaced by API calls to InfinitePay's customer database.

---

## Testing Strategy

### Philosophy
Tests validate behavior, not implementation. LLM calls are mocked in all non-live tests — fast, free, and deterministic. Live tests (`-m live`) call real APIs and validate prompt quality separately from unit behavior.

Real in-memory SQLite is used in tests rather than mocking database functions — this validates actual SQL queries, data types, and seed integrity. A `reseed_db` fixture resets state before each test.

### Test Suite

```
tests/
├── conftest.py                  # DISABLE_AUTH=true globally, shared fixtures
├── test_phase1.py               # Health, schema validation, basic routing
├── test_phase1_bugs.py          # Edge cases: empty DB, zeroed ops state
├── test_phase2.py               # Risk assessment: LOW/MEDIUM/HIGH paths
├── test_phase2_auth.py          # Auth middleware, DISABLE_AUTH bypass
├── test_phase3.py               # All 4 routing paths, guardrails stage 1
├── test_phase3_ops.py           # Ops DB persistence, interaction logging
├── test_e2e.py                  # Full HTTP round-trip for all 4 agents
├── test_knowledge_agent.py      # RAGResult model, multi-query retriever mock
├── test_risk_agent.py           # Structured output, signal detection
├── test_guardrails_extended.py  # Stage 1 + Stage 2 edge cases
├── test_ops_extended.py         # Background task non-fatal behavior
├── test_custom_refusal.py       # Out-of-scope routing
├── test_prompt_regression.py    # Routing + guardrails + tool usage regression
├── test_load.py                 # Concurrent requests, no deadlock
└── test_rag_quality.py          # [live] Golden set: 10 product questions
```

### Running Tests

```bash
# All tests — no API keys needed
pytest

# Verbose
pytest -v

# Specific suite
pytest tests/test_e2e.py
pytest tests/test_risk_agent.py
pytest tests/test_prompt_regression.py

# Live tests — require GEMINI_API_KEY and TAVILY_API_KEY
pytest -m live
```

### Mocking Strategy

```python
# Mock routing — test dispatch logic without LLM cost
with patch("app.agents.router.RouterAgent.classify") as mock_classify:
    mock_classify.return_value = AgentType.CUSTOMER_SUPPORT

# Mock guardrails — test routing assuming safe input
with patch("app.guardrails.guardrails._llm_check") as mock_guard:
    mock_guard.return_value = GuardrailResult(blocked=False)

# Mock risk — inject specific profile
with patch("app.agents.risk_agent.RiskAgent.run") as mock_risk:
    mock_risk.return_value = RiskAssessment(risk_level="HIGH", signals=[...])

# Real SQLite always used — never mock database functions
```

---

## Quick Start

### Prerequisites
- Docker and Docker Compose
- Google Gemini API key — [aistudio.google.com](https://aistudio.google.com) (free tier works)
- Tavily API key — [tavily.com](https://tavily.com) (free tier available)

### Setup

```bash
git clone <repo>
cd agent_swarm_case

cp .env.example .env
# Minimum: set GEMINI_API_KEY and TAVILY_API_KEY
# Set DISABLE_AUTH=true to skip Google OAuth for local testing

docker-compose up --build
```

App starts at **http://localhost:8000**.

First run triggers RAG ingestion automatically (~60s with contextual enrichment). Subsequent starts load from the persisted `chroma_db/` volume — fast.

### Expected startup output

```
INFO  app.core.startup  Starting up — checking knowledge base...
INFO  app.rag.retriever Chroma collection empty — triggering ingestion
INFO  scripts.ingest    Scraping 18 URLs...
INFO  scripts.ingest    Ingest complete. 186 documents in 'infinitepay_docs'.
INFO  uvicorn.error     Application startup complete.
```

### Seeding the ops dashboard

To pre-populate the analytics dashboard with 7 days of realistic interaction history:

```bash
docker-compose exec app python scripts/seed_ops.py
```

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GEMINI_API_KEY` | Yes* | — | Primary LLM |
| `TAVILY_API_KEY` | Yes | — | Web search fallback |
| `GEMINI_MODEL` | No | `gemini-2.5-flash-lite` | Model identifier |
| `GROQ_API_KEY` | No | — | Alternative LLM provider |
| `GOOGLE_CLIENT_ID` | Prod only | — | OAuth2 client ID |
| `GOOGLE_CLIENT_SECRET` | Prod only | — | OAuth2 client secret |
| `ALLOWED_EMAILS` | Prod only | — | Comma-separated authorized emails |
| `SESSION_SECRET_KEY` | Prod only | `dev-secret-change-in-production` | Session encryption |
| `DISABLE_AUTH` | No | `false` | Set `true` to bypass OAuth |
| `MOCK_DB_PATH` | No | `mock.db` | File path for mock database |
| `OPS_DB_PATH` | No | `ops.db` | File path for ops database |
| `PORT` | No | `8000` | Server port |

---

## Design Decisions

### 1. Hybrid router: regex first, confidence-scored LLM fallback
Regex handles ~50% of traffic at zero LLM cost. The LLM fallback adds a confidence score — ambiguous classifications default to ESCALATION rather than routing incorrectly. Explicit beats implicit: regex rules are testable and debuggable in a way pure LLM routing is not.

### 2. Three-stage input guardrails
Stage 1b (benign fast-pass) means ~90% of legitimate messages never pay an LLM cost. Only genuinely ambiguous content reaches Stage 2. Failure default is permissive — blocking on LLM failure would degrade legitimate users more than the rare false negative.

### 3. Output guardrails
Input filtering is not enough — the LLM can still produce harmful or hallucinated output from safe input. Output guardrails check grounding and safety before the response reaches the user. Runs after CRAG, so the bar is high for a response to reach this stage already flagged.

### 4. RAG: retrieval quality over retrieval simplicity
Four layers of quality improvement over basic similarity search: contextual enrichment (every chunk carries page summary), hybrid retrieval (semantic + keyword), multi-query expansion (3 variations per question), and CRAG self-evaluation (grounding check against real retrieved context). The result is a retriever that finds the right content more often and knows when it hasn't.

### 5. RiskAgent runs in parallel
`ThreadPoolExecutor` runs the LLM response and risk assessment simultaneously. The user gets the same latency regardless of risk outcome. The escalation decision is made in code, not by the LLM — deterministic and testable.

### 6. Ops Intelligence as background task
Analytics has no impact on the user's answer. `FastAPI.BackgroundTasks` runs classification and memory update after the response is sent. Failures are logged and dropped — a production system would use a message queue with retry.

### 7. User memory persists across sessions
`user_memory` table in `ops_db` stores a running summary of each user's interaction history. The CustomerSupportAgent loads it via tool at the start of every conversation. Users don't repeat themselves across sessions.

### 8. HumanRedirectAgent is deterministic
The decision to escalate is never made by an LLM. It is made by the router (explicit escalation keywords), the RiskAgent (HIGH risk structured output), or low router confidence. The redirect agent only formats the handoff payload.

### 9. Real SQLite in tests, not mocked functions
Mocking `get_account_status()` to return a hardcoded dict would let broken SQL go undetected. Real in-memory SQLite validates actual queries, data types, and seed integrity. The `reseed_db` fixture ensures determinism.

---

## How LLM Tools Were Used

**Claude Code** was the primary development environment throughout — architecture scaffolding, TDD workflow, async FastAPI test patterns, prompt iteration, and the React frontend.

**Architecture decisions** validated conversationally before implementation: three-stage guardrails (latency tradeoff), parallel RiskAgent execution, background task pattern for ops intelligence, CRAG self-evaluation design.

**Prompt engineering iterations:**
- Router prompt: ~5 iterations to correctly separate account intent from product intent
- Guardrails prompt: tuned for Portuguese profanity and Brazilian financial jargon
- RiskAgent structured output: field names and Literal choices explicitly in system prompt to prevent hallucinated Pydantic fields
- CustomerSupportAgent tool sequence: mandatory ordering in prompt after observing the agent answering from context instead of calling tools

**CRAG context fix**: Claude Code identified that the grounding evaluator was receiving the response as its own context (circular), and restructured the RAG chain to use `RunnablePassthrough.assign()` so retrieved documents stay in scope through to the evaluation step.

---

## Project Structure

```
agent_swarm_case/
├── app/
│   ├── main.py
│   ├── agents/
│   │   ├── router.py                  # Hybrid classifier + confidence score
│   │   ├── knowledge_agent.py         # RAG + CRAG + web search
│   │   ├── customer_support_agent.py  # 5 tools + parallel risk
│   │   ├── risk_agent.py              # Structured fraud assessment
│   │   ├── human_redirect_agent.py    # Deterministic escalation
│   │   ├── ops_intelligence_agent.py  # Async interaction classifier
│   │   └── ops_analyst_agent.py       # Briefing generator
│   ├── api/
│   │   ├── chat.py          # POST /chat, GET /health (real checks)
│   │   ├── auth.py          # Google OAuth 2.0
│   │   └── ops.py           # /ops/insights, /ops/escalations, /ops/briefing
│   ├── core/
│   │   ├── llm.py           # Provider factory
│   │   ├── prompts.py       # All system prompts + CRAG/query expansion prompts
│   │   ├── auth_middleware.py
│   │   └── startup.py       # RAG init on startup
│   ├── db/
│   │   ├── mock_db.py       # File-backed SQLite: accounts, transactions, plan_rates
│   │   └── ops_db.py        # Persistent SQLite: interaction_logs, user_memory, escalations
│   ├── guardrails/
│   │   └── guardrails.py    # Input + output guardrails
│   ├── rag/
│   │   ├── retriever.py     # EnsembleRetriever + MultiQueryRetriever + BM25
│   │   └── chain.py         # LCEL chain → RAGResult(answer, context, sources)
│   ├── schemas/
│   │   └── chat.py          # ChatRequest, ChatResponse, AgentType, RouterDecision
│   └── static/              # Built React SPA
├── frontend/
│   ├── src/
│   │   ├── components/      # ChatInterface, OpsDashboard
│   │   ├── hooks/           # useChat, useAuth, useOpsData
│   │   └── api/client.js
│   └── vite.config.js
├── tests/                   # Full pytest suite
├── scripts/
│   ├── ingest.py            # RAG ingestion with contextual enrichment
│   └── seed_ops.py          # Ops dashboard seed (7 days, 33 interactions)
├── connectors/
│   └── onepassword_connector.py
├── chroma_db/               # Generated — Chroma collection + BM25 index
├── mock.db                  # Generated — persistent mock customer data
├── ops.db                   # Persistent ops logs
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── pytest.ini
└── .env.example
```