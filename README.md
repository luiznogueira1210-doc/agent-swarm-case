# AgentSwarm — InfinitePay Candidate Challenge

## Overview

AgentSwarm is a multi-agent customer support system built for InfinitePay using FastAPI, LangChain, and Google Gemini. Incoming messages are first filtered through a three-stage content guardrail, then classified by a router into one of four specialized agents: a RAG-backed knowledge agent (Chroma + Tavily), a customer support agent (account/transaction lookups), a human escalation agent, or a custom scope-refusal handler. Every completed interaction is logged asynchronously to an operations database and surfaced through a React analytics dashboard. Google OAuth protects all endpoints and a single Docker image deploys to Railway with zero configuration changes.

---

## Architecture

```mermaid
flowchart TD
    A[HTTP Request] --> B[Guardrails\nStage 1: Regex\nStage 1b: Benign fast-pass\nStage 2: Gemini LLM]
    B -->|blocked| C[403 Response]
    B -->|allowed / reframed| D[Router Agent\nRule-based + Gemini fallback]
    D -->|KNOWLEDGE| E[Knowledge Agent\nRAG search + Web search]
    D -->|CUSTOMER_SUPPORT| F[Customer Support Agent\nAccount + Transaction tools]
    D -->|ESCALATION| G[Human Redirect Agent\nDeterministic handoff payload]
    D -->|CUSTOM| H[Scope Refusal\nNo LLM call]
    E & F & G & H --> I[HTTP 200 Response]
    I --> J[Background Task]
    J --> K[Ops Intelligence Agent\nStructured classification]
    K --> L[(ops.db\nSQLite)]
    L --> M[GET /ops/insights\nAnalytics dashboard]
```

### Layer Descriptions

| Layer | Location | Responsibility |
|-------|----------|----------------|
| API | `app/api/chat.py`, `app/api/ops.py` | HTTP contract, request validation, response formatting |
| Auth | `app/api/auth.py`, `app/core/auth_middleware.py` | Google OAuth 2.0, session middleware, `require_auth` dependency |
| Guardrails | `app/guardrails/guardrails.py` | Three-stage content moderation before routing |
| Router | `app/agents/router.py` | Fast-path rule classification + LLM fallback |
| Agents | `app/agents/` | Domain-specific handlers (Knowledge, Support, Escalation, Custom) |
| RAG | `app/rag/retriever.py`, `app/rag/chain.py` | Chroma vector store + LCEL pipeline |
| Data | `app/db/mock_db.py`, `app/db/ops_db.py` | Mock account/transaction SQLite + ops logging |
| LLM | `app/core/llm.py` | Centralized Gemini client with 1Password fallback |
| Frontend | `frontend/` → `app/static/` | React + Vite SPA served as static files |

### Message Flow

1. `POST /chat` hits `app/api/chat.py:chat()`
2. `require_auth` dependency validates session (bypassed when `DISABLE_AUTH=true`)
3. Guardrails check: regex → benign fast-pass → Gemini LLM (blocks or reframes)
4. `RouterAgent.classify()` → rule-based patterns or LLM fallback → `AgentType`
5. `_dispatch()` instantiates specialized agent and calls `.run()`
6. Background task: `OperationsIntelligenceAgent` classifies and logs to `ops.db`
7. HTTP 200 response with `agent_used`, `response`, and `metadata` (risk signals if applicable)

---

## Agent Descriptions

### Router Agent (`app/agents/router.py`)
Classifies messages using compiled regex fast-paths first (account/balance keywords → `CUSTOMER_SUPPORT`, escalation keywords → `ESCALATION`, out-of-scope patterns → `CUSTOM`). Ambiguous messages fall back to a single Gemini LLM call. Temperature: 0.0 for deterministic output.

### Knowledge Agent (`app/agents/knowledge_agent.py`)
LangChain tool-calling agent with two tools:
- **`rag_search`** — Chroma similarity search over ingested InfinitePay content
- **`web_search`** — Tavily API (max 3 results) as fallback when RAG returns insufficient context

Runs with `max_iterations=5`. Responds in the user's language.

### Customer Support Agent (`app/agents/customer_support_agent.py`)
LangChain tool-calling agent backed by in-memory SQLite (`app/db/mock_db.py`):
- **`get_account_status`** — returns plan, status, and balance for a `user_id`
- **`get_transaction_history`** — returns up to 5 recent transactions

Detects escalation intent (keywords or `ESCALATE` in LLM output) and delegates to `HumanRedirectAgent`. Also invokes `RiskAgent` for high-value accounts to assess fraud signals.

### Risk Agent (`app/agents/risk_agent.py`)
Produces a structured `RiskAssessment` Pydantic model (`risk_level`, `signals`, `reasoning`, `recommended_action`, `human_briefing`) using Gemini's `with_structured_output()`. Risk signals include suspended accounts, large suspicious debits, chargebacks, and high-frequency transaction patterns.

### Human Redirect Agent (`app/agents/human_redirect_agent.py`)
Deterministic — no LLM call. Returns a structured JSON handoff payload with `type`, `reason`, `user_id`, and `original_message`. Used for explicit human escalation requests and high-risk accounts.

### Operations Intelligence Agent (`app/agents/ops_intelligence_agent.py`)
Runs as a background task after every chat response. Produces a structured `OpsClassification` (`interaction_type`, `summary`, `patterns`) and persists it to `ops.db` via `log_interaction()`. Never blocks the HTTP response.

---

## RAG Pipeline

### Ingestion (`scripts/ingest.py`)
- Scrapes 18 InfinitePay product pages (maquininha, PDV, link de pagamento, conta digital, etc.)
- Splits content into chunks with `RecursiveCharacterTextSplitter` (chunk_size=1000, overlap=200)
- Embeds with `GoogleGenerativeAIEmbeddings` (model: `models/text-embedding-004`)
- Persists to `chroma_db/` via Chroma's persistent client

### Startup Guard (`app/core/startup.py`)
On app startup, checks the Chroma collection count. If empty (first run or missing volume), triggers ingestion automatically. Non-fatal: logs warning and allows app to start even if ingestion fails.

### Retrieval at Inference (`app/rag/chain.py`)
```
retriever | format_docs | prompt | Gemini | StrOutputParser
```
`get_rag_chain()` returns a lazy-initialized LCEL chain cached with `@lru_cache`. `get_retriever()` returns a Chroma similarity search retriever (k=4).

### Web Search Fallback
If `rag_search` returns insufficient information, `KnowledgeAgent` calls `web_search` (Tavily) automatically within the same agent execution loop.

---

## Guardrails

Three-stage pipeline applied before every message reaches the router:

| Stage | Method | Catches |
|-------|--------|---------|
| Stage 1 | Regex blocklist | Profanity, exploit keywords (SQL injection, prompt injection, `DROP TABLE`, etc.) |
| Stage 1b | Benign fast-pass | Common safe messages (greetings, product questions) skip Stage 2 for latency |
| Stage 2 | Gemini LLM | Borderline content — classifies as `allowed`, `disallowed`, or `reframe` |

**Reframe**: borderline messages are rephrased into safe equivalents that continue to the router (e.g., overly blunt complaints → neutral service inquiries).

**Failure default**: if the Stage 2 LLM call fails for any reason, the message is allowed through (safe default, logs warning). Blocking on LLM failure would be a worse user experience than rare false negatives.

---

## Quick Start (Local)

### Prerequisites
- Python 3.11+
- Docker and Docker Compose
- Google Gemini API key ([aistudio.google.com](https://aistudio.google.com))
- Tavily API key ([tavily.com](https://tavily.com)) — free tier available

### Setup

```bash
git clone <repo>
cd agent_swarm_case

cp .env.example .env
# Edit .env — fill in GEMINI_API_KEY and TAVILY_API_KEY at minimum
# Set DISABLE_AUTH=true to skip Google OAuth for local testing

docker-compose up --build
```

The app starts at **http://localhost:8000**. On first run, RAG ingestion runs automatically (~30s).

### Expected output
```
INFO  app.core.startup Starting up — checking knowledge base...
INFO  app.rag.retriever Chroma collection empty — triggering ingestion
INFO  scripts.ingest Ingested 18 URLs, 142 chunks
INFO  uvicorn.error Application startup complete.
```

---

## Quick Start (Railway)

1. Fork this repo and connect it to [Railway](https://railway.app)
2. Railway detects `railway.json` and builds from `Dockerfile` automatically
3. Set these environment variables in Railway dashboard → Variables:

```
GEMINI_API_KEY=...
TAVILY_API_KEY=...
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
ALLOWED_EMAILS=your@email.com
SESSION_SECRET_KEY=<generate a random 32-char string>
DISABLE_AUTH=false
```

4. Deploy — Railway handles `$PORT` injection automatically via `CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`

**Persistent storage note**: Mount a Railway volume at `/app/chroma_db` to preserve RAG data across deploys. Without it, ingestion re-runs on every deploy (~30s startup overhead). `ops.db` is committed to the repo and survives redeploys.

---

## Running Tests

```bash
# All tests — no live API keys needed (LLM calls are mocked)
pytest

# Verbose with test names
pytest -v

# Individual suites
pytest tests/test_phase1.py      # Health, chat schema, basic routing
pytest tests/test_phase2.py      # Risk assessment, HIGH/MEDIUM risk paths
pytest tests/test_phase3.py      # Customer support, guardrails, human redirect
pytest tests/test_e2e.py         # End-to-end all 4 routing paths
pytest tests/test_phase1_bugs.py # Ops empty state fixes
pytest tests/test_phase2_auth.py # Auth middleware, DISABLE_AUTH bypass

# Live tests (require real GEMINI_API_KEY and TAVILY_API_KEY)
pytest -m live
```

**What each suite covers:**

| Suite | Coverage |
|-------|----------|
| `test_phase1.py` | Health endpoint, chat endpoint schema, default metadata |
| `test_phase2.py` | Risk assessment LOW/HIGH paths, risk metadata in response |
| `test_phase3.py` | All 4 agent routing paths, guardrails stage 1, reseed fixture |
| `test_e2e.py` | Full HTTP round-trip for all agents |
| `test_knowledge_agent.py` | RAG chain, ingestion constants, KnowledgeAgent.run() |
| `test_risk_agent.py` | RiskAgent structured output, signal detection |
| `test_guardrails_extended.py` | Stage 1 + Stage 2 guardrails edge cases |
| `test_ops_extended.py` | Ops intelligence non-fatal failure, response shape |
| `test_phase1_bugs.py` | Empty DB → zeroed response, query error graceful handling |
| `test_phase2_auth.py` | require_auth dependency, 401 without session, bypass with DISABLE_AUTH |
| `test_adversarial.py` | SQL injection, jailbreak attempts, AML probes |

---

## Test Users

| user_id | Name | Status | Plan | Balance | Risk Profile |
|---------|------|--------|------|---------|--------------|
| `user_001` | Alice Souza | active | pro | R$5,000 | LOW — normal activity |
| `user_002` | Bruno Lima | active | basic | R$120 | LOW — minimal transactions |
| `user_003` | Carla Mendes | suspended | pro | R$0 | **HIGH** — 2 large suspicious debits + estorno within 24h |
| `user_004` | Diego Ferreira | active | basic | R$800 | MEDIUM — 2 chargebacks on record |
| `user_005` | Eva Rodrigues | active | pro | R$25,000 | MEDIUM — 8 transactions in 2 hours (frequency anomaly) |
| `user_006` | Felipe Santos | active | basic | R$0 | LOW — account zeroed by single debit |
| `user_007` | Gisele Alves | under_review | pro | R$3,200 | MEDIUM — 1 chargeback, account under review |

Use `user_003` to trigger the HIGH risk path and `user_001` for normal support flows.

---

## How I Used LLM Tools

**Claude Code (this implementation):** Used as the primary coding assistant throughout. Claude Code handled architecture scaffolding, TDD workflow (writing tests before implementation), debugging mock/patch strategies for async FastAPI tests, and the full frontend build (React + Vite). The complexity routing and phase-based execution came from a custom QIBUILD workflow that Claude Code orchestrates.

**Claude for architecture review:** Used conversationally to validate design decisions — particularly the three-stage guardrails design (regex → benign fast-pass → LLM), the background task pattern for ops intelligence (keeping p50 latency low), and the structured output approach for RiskAssessment.

**Prompt iteration:** The router system prompt went through ~5 iterations. Early versions used too broad KNOWLEDGE routing (product questions AND account questions both went to KnowledgeAgent). Splitting on "account/transaction intent" vs "product/information intent" resolved the misrouting. The guardrails prompt was tuned to handle Portuguese profanity and Brazilian finance jargon correctly.

**Gemini structured output:** `with_structured_output()` required prompt engineering to avoid hallucinated Pydantic fields. Final approach: include the exact field names and Literal choices in the system prompt.

---

## Design Decisions

### 1. Three-stage guardrails over a single LLM call
**Decision:** Added a regex fast-path (Stage 1) and a benign fast-pass (Stage 1b) before the LLM stage.
**Tradeoff:** More code, but p50 latency drops significantly — most messages are either clearly safe (benign fast-pass, ~0ms) or clearly blocked (regex, ~0ms). Only ambiguous messages pay the LLM cost (~300ms). Alternative (single LLM call for all guardrails) would add 300ms to every request.

### 2. Background task for ops intelligence
**Decision:** `OperationsIntelligenceAgent` runs via `FastAPI.BackgroundTasks`, not inline.
**Tradeoff:** Ops data lags by ~1 request, but the HTTP response is not blocked by a second LLM call. Given that ops data is for analytics (not real-time user-facing), this is the right tradeoff. If ops classification fails, the user still gets their answer.

### 3. SQLite for both mock data and ops logging
**Decision:** Two separate SQLite files (`mock_db` in-memory, `ops.db` file-backed).
**Tradeoff:** Simple for a challenge — no Postgres/Redis setup overhead. In production, `ops.db` would be a proper analytics database (BigQuery or Postgres). The module-level singleton pattern means connections are not thread-safe for concurrent writes, acceptable for this use case.

### 4. DISABLE_AUTH env var for test bypass
**Decision:** `require_auth` returns `"test@test.com"` when `DISABLE_AUTH=true`, no session check.
**Tradeoff:** Adds a bypass that must be disabled in production. Alternative (a separate test-only dependency override) would require more test infrastructure. The env var approach is simple and the risk is documented in `.env.example` with a clear comment.

### 5. React + Vite building to `app/static/`
**Decision:** Compile the React SPA into `app/static/` so FastAPI serves it unchanged — no Node.js process in production.
**Tradeoff:** Requires running `npm run build` after frontend changes (not a live dev server in production). This keeps the Docker image simple (Python-only runtime) and avoids a reverse proxy. For a team project, a proper CDN + separate frontend deploy would be preferable.
