# Buzz — InfinitePay Support Assistant

## Overview

Buzz is a multi-agent customer support system built for InfinitePay using FastAPI, LangChain, and Google Gemini. It was developed as a coding challenge and implements a production-grade agentic architecture: messages pass through a three-stage content guardrail, are classified by a hybrid rule+LLM router, and dispatched to one of four specialized agents — a RAG-backed knowledge agent (Chroma + Tavily), a customer support agent with real account and transaction tools, a deterministic human escalation agent, or a scope-refusal handler. Every interaction is logged asynchronously to an ops database and surfaced through a React analytics dashboard. Google OAuth protects all endpoints. A single Docker image deploys to Railway with zero configuration changes.

---

## Architecture

```mermaid
flowchart TD
    A[HTTP POST /chat] --> B[Auth\nrequire_auth dependency]
    B --> C[Guardrails\nStage 1: Regex\nStage 1b: Benign fast-pass\nStage 2: Gemini LLM]
    C -->|blocked| D[403 — blocked response]
    C -->|allowed / reframed| E[Router Agent\n7 regex rules + Gemini fallback\ntemp=0.0]
    E -->|KNOWLEDGE| F[Knowledge Agent\nRAG search Chroma k=4\nTavily web search fallback]
    E -->|CUSTOMER_SUPPORT| G[Customer Support Agent\nget_account_status tool\nget_transaction_history tool\nget_plan_rates tool\nParallel RiskAgent check]
    E -->|ESCALATION| H[Human Redirect Agent\nDeterministic — zero LLM calls\nStructured handoff payload]
    E -->|CUSTOM| I[Scope Refusal\nNo LLM call\nStatic response]
    F & G & H & I --> J[HTTP 200 Response\nagent_used + response + metadata]
    J --> K[FastAPI BackgroundTask]
    K --> L[Ops Intelligence Agent\nStructured OpsClassification\nNever blocks response]
    L --> M[(ops.db SQLite\ninteraction_logs)]
    M --> N[GET /ops/insights\nGET /ops/briefing\nAnalytics dashboard]
```

### Layers

| Layer | Location | Responsibility |
|-------|----------|----------------|
| API | `app/api/chat.py`, `app/api/ops.py` | HTTP contract, request validation, response assembly |
| Auth | `app/api/auth.py`, `app/core/auth_middleware.py` | Google OAuth 2.0, session middleware, `require_auth` dependency |
| Guardrails | `app/guardrails/guardrails.py` | Three-stage content moderation before any routing |
| Router | `app/agents/router.py` | 7 compiled regex fast-paths + Gemini LLM fallback |
| Agents | `app/agents/` | KnowledgeAgent, CustomerSupportAgent, RiskAgent, HumanRedirectAgent, OpsIntelligenceAgent, OpsAnalystAgent |
| RAG | `app/rag/retriever.py`, `app/rag/chain.py` | Chroma vector store + LCEL pipeline |
| Data | `app/db/mock_db.py`, `app/db/ops_db.py` | In-memory mock accounts/transactions/plan rates + persistent ops logs |
| LLM | `app/core/llm.py` | Centralized provider factory (Gemini / Groq / Vertex) |
| Frontend | `frontend/` → `app/static/` | React + Vite SPA served as static files by FastAPI |

### Message Flow

1. `POST /chat` → `require_auth` validates session (bypassed via `DISABLE_AUTH=true`)
2. **Guardrails**: regex blocklist → benign fast-pass → Gemini LLM semantic check
3. **Router**: 7 compiled regex rules (zero LLM cost for ~50% of traffic) → LLM fallback for ambiguous messages → `AgentType`
4. **Dispatch**: specialized agent `.run()` called with message + user_id + conversation history
5. **Parallel**: `CustomerSupportAgent` invokes `RiskAgent` concurrently via `ThreadPoolExecutor`
6. **Background**: `OperationsIntelligenceAgent` classifies and logs to `ops.db` — never blocks the HTTP response
7. **Response**: `agent_used` + `response` + `metadata` (risk signals when applicable)

---

## Agents

### Router Agent (`app/agents/router.py`)
Classifies messages using 7 compiled regex fast-paths first — account/balance keywords → `CUSTOMER_SUPPORT`, escalation phrases → `ESCALATION`, out-of-scope patterns → `CUSTOM`. Ambiguous messages fall back to a single Gemini call at `temperature=0.0`. Approximately 50% of production traffic matches a regex rule and never pays an LLM cost.

### Knowledge Agent (`app/agents/knowledge_agent.py`)
LangChain tool-calling agent with two tools:
- **`rag_search`** — Chroma similarity search (k=4) over 18 ingested InfinitePay product pages
- **`web_search`** — Tavily API (max 3 results) as automatic fallback when RAG returns insufficient context

Runs with `max_iterations=5`. Responds in the user's language (PT or EN detected from input).

### Customer Support Agent (`app/agents/customer_support_agent.py`)
LangChain tool-calling agent backed by in-memory SQLite with three tools:
- **`get_account_status`** — returns plan, status, balance, monthly revenue, and suspension reason
- **`get_transaction_history`** — returns up to 6 recent transactions with merchant names and types
- **`get_plan_rates`** — returns the specific debit/credit/pix rates for the user's plan tier

Invokes `RiskAgent` concurrently for every request. On HIGH risk → delegates to `HumanRedirectAgent`. On detected escalation intent (keywords or `ESCALATE` signal in LLM output) → same delegation. Responds with plan-aware, human-toned messages including upsell context when appropriate.

### Risk Agent (`app/agents/risk_agent.py`)
Produces a structured `RiskAssessment` Pydantic model using Gemini's `with_structured_output()`:
- Fields: `risk_level` (LOW/MEDIUM/HIGH), `signals`, `reasoning`, `recommended_action`, `human_briefing`
- Signals detected: suspended accounts, sequential large debits, estorno patterns, chargebacks, high-frequency transaction anomalies

### Human Redirect Agent (`app/agents/human_redirect_agent.py`)
Deterministic — zero LLM calls. Returns a structured JSON handoff payload with `type`, `reason`, `user_id`, and `original_message`. Used for explicit escalation requests and HIGH risk accounts.

### Operations Intelligence Agent (`app/agents/ops_intelligence_agent.py`)
Runs as a FastAPI `BackgroundTask` after every chat response. Produces a structured `OpsClassification` (`interaction_type`, `summary`, `patterns`) and persists to `ops.db`. Failures are logged and ignored — the user response is never blocked by ops logging.

### Ops Analyst Agent (`app/agents/ops_analyst_agent.py`)
Generates natural-language briefings from aggregated ops data on demand (`GET /ops/briefing`). Results cached for 5 minutes.

---

## RAG Pipeline

### Data Sources
18 InfinitePay product pages scraped at ingestion time:
`/maquininha`, `/maquininha-celular`, `/tap-to-pay`, `/pdv`, `/receba-na-hora`, `/gestao-de-cobranca-2`, `/link-de-pagamento`, `/loja-online`, `/boleto`, `/conta-digital`, `/conta-pj`, `/pix`, `/pix-parcelado`, `/emprestimo`, `/cartao`, `/rendimento`, `/taxas`, `/`

### Ingestion (`scripts/ingest.py`)
- Scrapes each URL with `BeautifulSoup4`
- Splits with `RecursiveCharacterTextSplitter` (chunk_size=1000, overlap=200)
- Embeds with `GoogleGenerativeAIEmbeddings` (`models/gemini-embedding-001`)
- Persists to `chroma_db/` via Chroma persistent client
- Collection name: `infinitepay_docs`

### Startup Guard (`app/core/startup.py`)
On app startup, checks the Chroma collection count. If empty (first run or missing volume), triggers full ingestion automatically (~30s). Non-fatal: app starts even if ingestion fails, with a warning log.

### Retrieval at Inference (`app/rag/chain.py`)
```
retriever (k=4) | format_docs | prompt | Gemini | StrOutputParser
```
`get_rag_chain()` is lazy-initialized and cached via `@lru_cache`. If RAG returns `NO_RESULTS`, the `KnowledgeAgent` automatically falls back to Tavily web search within the same agent execution loop.

---

## Guardrails

Three-stage pipeline applied before every message reaches the router. Designed to minimize LLM calls while maximizing coverage.

| Stage | Method | What it catches | LLM cost |
|-------|--------|-----------------|----------|
| Stage 1 | Regex blocklist | Profanity, SQL injection, prompt injection keywords, `DROP TABLE`, explicit harmful intent | Zero |
| Stage 1b | Benign fast-pass | Common safe patterns (greetings, product questions, balance queries) | Zero |
| Stage 2 | Gemini LLM | Borderline content — classifies as `allowed`, `disallowed`, or `reframe` | One LLM call |

**Reframe behavior**: borderline messages (e.g., overly aggressive complaints) are rephrased into neutral equivalents and continue to the router — the user's intent is preserved without the harmful framing.

**Failure mode**: if Stage 2 LLM call fails, the message is allowed through and a warning is logged. Failing closed (blocking on LLM failure) would degrade legitimate user experience more than the rare false negative this introduces.

**Coverage**: ~90% of benign messages pass via fast-pass (Stage 1b) and never reach Stage 2.

---

## Mock Data

The system uses in-memory SQLite to simulate a real customer database. All data is seeded at startup and reset between tests.

### Plan Tiers

| Plan | Revenue Threshold | PIX | Débito | Crédito 1x | Crédito 12x |
|------|------------------|-----|--------|------------|-------------|
| starter | R$0+ | 0% | 1,47% | 3,19% | 11,49% |
| basic | R$10.000+/mês | 0% | 1,09% | 2,99% | 10,49% |
| pro | R$50.000+/mês | 0% | 0,89% | 2,79% | 9,49% |
| premium | R$100.000+/mês | 0% | 0,75% | 2,69% | 8,99% |

Rates based on InfinitePay's publicly advertised pricing tiers (floors: Débito a partir de 0,75%, Crédito a partir de 2,69%).

### Test Users

| user_id | Name | Plan | Status | Balance | Monthly Revenue | Risk Profile |
|---------|------|------|--------|---------|-----------------|--------------|
| `user_001` | Alice Souza | pro | active | R$5.000 | R$72.000 | LOW — boutique, normal activity |
| `user_002` | João Martins | basic | active | R$2.000 | R$15.000 | LOW — small food business |
| `user_003` | Carla Mendes | pro | **suspended** | R$0 | R$85.000 | **HIGH** — sequential large debits + estorno within 24h |
| `user_004` | Pedro Costa | basic | active | R$3.200 | R$8.000 | MEDIUM — 2 chargebacks on record (AutoPeças) |
| `user_005` | Ana Lima | starter | active | R$800 | R$3.000 | MEDIUM — 8 PIX transactions in 2 hours (frequency anomaly) |
| `user_006` | Rafael Silva | premium | active | R$18.000 | R$150.000 | LOW — high-volume electronics store |
| `user_007` | Beatriz Rocha | starter | active | R$0 | R$0 | NONE — prospect, no transactions yet |

**Demo paths:**
- `user_001` → normal support flow (balance, rates, transaction history)
- `user_003` → HIGH risk path (suspension, human redirect)
- `user_007` → prospect upsell path (no plan, agent explains starter + upgrade path)

### Why mock data instead of a real database

The mock database is intentional for this challenge: it creates a fully deterministic test environment where every user's risk profile, transaction history, and plan tier produces a predictable agent behavior. This makes the test suite reliable and the demo reproducible. In production, this layer would be replaced by API calls to InfinitePay's existing customer database.

---

## Testing Strategy

### Philosophy

Tests are written to validate behavior, not implementation. LLM calls are mocked in all non-live tests — this keeps the suite fast (no API latency), free (no token cost), and deterministic (no model variability). Live tests (`-m live`) call real APIs and are run separately when validating prompt quality.

### Test Structure

```
tests/
├── conftest.py               # DISABLE_AUTH=true globally, shared fixtures
├── test_phase1.py            # Health endpoint, schema validation, basic routing
├── test_phase1_bugs.py       # Edge cases: empty DB, zeroed ops state
├── test_phase2.py            # Risk assessment: LOW/MEDIUM/HIGH paths, metadata shape
├── test_phase2_auth.py       # Auth middleware: 401 without session, DISABLE_AUTH bypass
├── test_phase3.py            # All 4 agent routing paths, guardrails stage 1
├── test_phase3_ops.py        # Ops DB persistence, interaction logging
├── test_phase3_ops_frontend.py # Ops dashboard endpoint shapes
├── test_e2e.py               # Full HTTP round-trip for all 4 agents
├── test_knowledge_agent.py   # RAG chain, ingestion constants, KnowledgeAgent.run()
├── test_risk_agent.py        # RiskAgent structured output, signal detection
├── test_guardrails_extended.py # Stage 1 + Stage 2 edge cases, reframe behavior
├── test_ops_extended.py      # Ops intelligence non-fatal failure, response shape
├── test_custom_refusal.py    # Out-of-scope routing and static response
└── test_adversarial.py       # [live] SQL injection, jailbreak attempts, AML probes
```

### Running Tests

```bash
# All tests — no API keys needed (all LLM calls mocked)
pytest

# Verbose
pytest -v

# Stop on first failure
pytest -x

# Specific suite
pytest tests/test_phase1.py
pytest tests/test_e2e.py
pytest tests/test_risk_agent.py

# Live tests — require real GEMINI_API_KEY and TAVILY_API_KEY
pytest -m live
```

### What each suite covers

| Suite | What it validates |
|-------|------------------|
| `test_phase1.py` | Health endpoint, ChatRequest/ChatResponse schema, AgentType enum serialization |
| `test_phase2.py` | RiskAssessment Pydantic model, LOW path (normal response), HIGH path (escalation + metadata) |
| `test_phase3.py` | All 4 routing paths end-to-end, guardrails regex block, DB reseed fixture |
| `test_e2e.py` | Full HTTP round-trip: request in → correct agent → correct response shape |
| `test_knowledge_agent.py` | RAG chain initialization, rag_search tool, KnowledgeAgent.run() with mocked executor |
| `test_risk_agent.py` | Structured output parsing, signal detection for each risk profile |
| `test_guardrails_extended.py` | Regex patterns for 15+ attack types, benign fast-pass accuracy, LLM reframe |
| `test_ops_extended.py` | Background task non-fatal behavior, ops DB write, response shape consistency |
| `test_phase2_auth.py` | `require_auth` returns 401 without session, `DISABLE_AUTH=true` bypasses correctly |
| `test_adversarial.py` | Prompt injection, jailbreak framing, AML/financial crime probe detection |

### Mocking strategy

LLM calls are mocked at the lowest appropriate level:

```python
# Mock routing decision — test dispatch logic without paying LLM cost
with patch("app.agents.router.RouterAgent.classify") as mock_classify:
    mock_classify.return_value = AgentType.CUSTOMER_SUPPORT

# Mock guardrails LLM — test routing logic assuming guardrails passed
with patch("app.guardrails.guardrails._llm_check") as mock_guard:
    mock_guard.return_value = GuardrailResult(blocked=False)

# Mock risk assessment — inject specific risk profile
with patch("app.agents.risk_agent.RiskAgent.run") as mock_risk:
    mock_risk.return_value = RiskAssessment(risk_level="HIGH", signals=[...])
```

The real SQLite database (mock_db) is used in tests — not mocked — to validate that account lookups, transaction queries, and plan rate lookups work correctly with real SQL. A `reseed_db` fixture resets state before each test.

---

## Quick Start (Local)

### Prerequisites
- Python 3.11+
- Docker and Docker Compose
- Google Gemini API key ([aistudio.google.com](https://aistudio.google.com)) — free tier works
- Tavily API key ([tavily.com](https://tavily.com)) — free tier available

### Setup

```bash
git clone <repo>
cd agent_swarm_case

cp .env.example .env
# Minimum required: GEMINI_API_KEY, TAVILY_API_KEY
# Set DISABLE_AUTH=true to skip Google OAuth during local testing

docker-compose up --build
```

App starts at **http://localhost:8000**. First run triggers RAG ingestion automatically (~30s).

### Expected startup output
```
INFO  app.core.startup  Starting up — checking knowledge base...
INFO  app.rag.retriever Chroma collection empty — triggering ingestion
INFO  scripts.ingest    Ingested 18 URLs, 142 chunks
INFO  uvicorn.error     Application startup complete.
```

---

## Quick Start (Railway)

1. Fork this repo and connect to [Railway](https://railway.app)
2. Railway detects `railway.json` and builds from `Dockerfile` automatically
3. Set environment variables in Railway dashboard → Variables:

```
GEMINI_API_KEY=...
TAVILY_API_KEY=...
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
ALLOWED_EMAILS=your@email.com
SESSION_SECRET_KEY=<random 32-char string>
DISABLE_AUTH=false
```

4. Deploy — Railway injects `$PORT` automatically.

**Persistence**: mount a Railway volume at `/app/chroma_db` to preserve RAG embeddings across deploys. Without it, ingestion re-runs on every deploy (~30s overhead). `ops.db` survives redeploys as it is committed to the repo.

---

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `GEMINI_API_KEY` | Yes* | — | Primary LLM (Google Gemini) |
| `TAVILY_API_KEY` | Yes | — | Web search fallback in KnowledgeAgent |
| `GEMINI_MODEL` | No | `gemini-2.5-flash-lite` | Model identifier |
| `GROQ_API_KEY` | No | — | Alternative LLM provider |
| `GROQ_MODEL` | No | `llama-3.3-70b-versatile` | Groq model |
| `GOOGLE_APPLICATION_CREDENTIALS` | No | — | Vertex AI service account path |
| `GOOGLE_CLIENT_ID` | Prod only | — | OAuth2 client ID |
| `GOOGLE_CLIENT_SECRET` | Prod only | — | OAuth2 client secret |
| `ALLOWED_EMAILS` | Prod only | — | Comma-separated authorized emails or `@domain.com` suffixes |
| `SESSION_SECRET_KEY` | Prod only | `dev-secret-change-in-production` | Session encryption key |
| `DISABLE_AUTH` | No | `false` | Set `true` to bypass Google OAuth (dev/testing) |
| `USE_1PASSWORD` | No | `false` | Fetch `GEMINI_API_KEY` from 1Password vault |
| `PORT` | No | `8000` | Server port |

*If `GROQ_API_KEY` is set, Groq is used instead of Gemini. If `GOOGLE_APPLICATION_CREDENTIALS` is set, Vertex AI is used.

---

## Design Decisions

### 1. Hybrid router: regex first, LLM fallback
**Why**: A pure LLM router adds ~300ms to every request. Most customer messages follow predictable patterns (balance, transactions, escalation). Seven compiled regex rules handle ~50% of traffic at zero LLM cost. The LLM fallback handles the long tail of ambiguous messages.

**Tradeoff**: Regex rules need maintenance as new query patterns emerge. But the cost saving justifies the extra code — and the rules are explicit, testable, and debuggable in a way that pure LLM routing is not.

### 2. Three-stage guardrails instead of a single LLM call
**Why**: Every message passing through a guardrails LLM call would add ~300ms to p50 latency. Stage 1 (regex) catches obvious attacks at zero cost. Stage 1b (benign fast-pass) lets clearly safe messages skip Stage 2 entirely — ~90% of traffic. Only genuinely ambiguous content pays the LLM cost.

**Tradeoff**: More code paths to maintain. The failure default (allow on LLM error) is permissive — acceptable here because the regex stage already catches the most dangerous patterns.

### 3. RiskAgent runs in parallel, not inline
**Why**: Risk assessment can run concurrently with the customer support LLM call using `ThreadPoolExecutor`. The response includes risk signals without paying sequential latency.

**Tradeoff**: SQLite contention under high load (both threads may hit the DB simultaneously). Acceptable at this scale; in production, async I/O and a proper DB would remove the contention.

### 4. Ops Intelligence as a background task
**Why**: Ops classification is analytics — it has no impact on the user's answer. Running it inline would block the HTTP response for a second LLM call that the user never sees. FastAPI `BackgroundTasks` lets it run after the response is sent.

**Tradeoff**: Ops data lags by one request. On failure, the interaction is lost from analytics (not re-queued). Acceptable for a dashboard use case; a production system would use a message queue with retry.

### 5. HumanRedirectAgent is deterministic
**Why**: Human escalation should never depend on an LLM to decide whether to escalate. The decision is made before the agent runs — either by the router (explicit escalation keywords) or by the RiskAgent (HIGH risk flag). The redirect agent only formats the handoff payload.

**Tradeoff**: None. This is the right call — LLM-based escalation decisions are non-deterministic and untestable.

### 6. Conversation history passed via request, not server-side session
**Why**: Stateless agents are independently testable and horizontally scalable. The frontend maintains the last 3 turns (6 messages) and sends them with each request. Agents prepend history to the LangChain message list.

**Tradeoff**: History is limited to what the client sends. If the client resets or reloads, history is lost. Acceptable for a support use case where sessions are typically short.

### 7. DISABLE_AUTH for test bypass
**Why**: `require_auth` returns `"test@test.com"` when `DISABLE_AUTH=true`. This lets the full test suite run without Google OAuth credentials — no browser, no OAuth flow, no session cookie management.

**Tradeoff**: A bypass flag that must be disabled in production. Risk is documented and the flag is checked in the auth middleware explicitly.

### 8. Mock database over mocked function calls in tests
**Why**: Using real in-memory SQLite in tests (rather than mocking `get_account_status()`) validates the actual SQL queries, data types, and seed data integrity. A mock that returns a hardcoded dict would let broken SQL go undetected.

**Tradeoff**: Tests depend on seed data correctness. A `reseed_db` fixture resets state before each test to ensure determinism.

---

## How LLM Tools Were Used

**Claude Code** was the primary development environment throughout the project. It handled architecture scaffolding, the TDD workflow (tests written before implementation), debugging of async FastAPI test patterns (ASGITransport + pytest-asyncio), prompt iteration for all agents, and the full React + Vite frontend build.

**Specific contributions by area:**

- **Architecture**: the three-stage guardrails design, the background task pattern for ops intelligence, and the parallel RiskAgent execution were all validated through conversational architecture review before implementation.
- **Prompt engineering**: the router system prompt went through ~5 iterations. Early versions routed product questions AND account questions to KnowledgeAgent — splitting on "account/transaction intent vs. product/information intent" fixed the misrouting. Guardrails prompts were tuned specifically for Portuguese profanity and Brazilian financial jargon.
- **Structured output**: `with_structured_output()` for RiskAssessment required prompt engineering to prevent hallucinated Pydantic fields. The fix was to include exact field names and `Literal` choices in the system prompt.
- **Test strategy**: the mock/patch hierarchy (router → guardrails → LLM → risk) was designed iteratively to isolate each layer while keeping tests readable.

---

## Project Structure

```
agent_swarm_case/
├── app/
│   ├── main.py               # FastAPI entry point, middleware, lifespan
│   ├── agents/
│   │   ├── router.py         # Hybrid classifier (regex + LLM)
│   │   ├── knowledge_agent.py      # RAG + web search
│   │   ├── customer_support_agent.py # Account tools + risk
│   │   ├── risk_agent.py           # Fraud assessment (structured output)
│   │   ├── human_redirect_agent.py # Deterministic escalation
│   │   ├── ops_intelligence_agent.py # Async interaction classifier
│   │   └── ops_analyst_agent.py    # Briefing generator
│   ├── api/
│   │   ├── chat.py           # POST /chat, GET /health, GET /users
│   │   ├── auth.py           # Google OAuth 2.0 flow
│   │   └── ops.py            # GET /ops/insights, /ops/briefing
│   ├── core/
│   │   ├── llm.py            # LLM provider factory
│   │   ├── prompts.py        # All system prompt constants
│   │   ├── auth_middleware.py # require_auth dependency
│   │   └── startup.py        # RAG initialization on startup
│   ├── db/
│   │   ├── mock_db.py        # In-memory SQLite: accounts, transactions, plan_rates
│   │   └── ops_db.py         # Persistent SQLite: interaction_logs
│   ├── guardrails/
│   │   └── guardrails.py     # Three-stage content filter
│   ├── rag/
│   │   ├── retriever.py      # Chroma + Gemini embeddings
│   │   └── chain.py          # LCEL retrieval chain
│   ├── schemas/
│   │   └── chat.py           # ChatRequest, ChatResponse, AgentType
│   └── static/               # Built React SPA (Vite output)
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── components/       # ChatInterface, OpsDashboard, etc.
│   │   ├── hooks/            # useChat, useAuth, useOpsData
│   │   └── api/client.js     # HTTP client
│   └── vite.config.js
├── tests/                    # Pytest suite (see Testing section)
├── scripts/
│   ├── ingest.py             # RAG ingestion script
│   └── seed_ops.py           # Ops DB seed for demo
├── connectors/
│   └── onepassword_connector.py
├── chroma_db/                # Generated — Chroma vector store
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── pytest.ini
└── .env.example
```