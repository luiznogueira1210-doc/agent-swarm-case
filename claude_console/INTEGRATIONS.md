# External Integrations

**Analysis Date:** 2026-04-17

## APIs & External Services

**LLM & Embeddings:**
- Google Gemini API - LLM backbone for agent reasoning, guardrails, and RAG
  - SDK/Client: `langchain-google-genai` (ChatGoogleGenerativeAI wrapper)
  - Auth: `GEMINI_API_KEY` (direct API key)
  - Alt Auth: `GOOGLE_APPLICATION_CREDENTIALS` + Vertex AI (service account JSON path)
  - Models used: `gemini-2.0-flash` (default LLM), `models/text-embedding-004` (embeddings)
  - Where used: `app/core/llm.py` (LLM initialization), `app/rag/retriever.py` (embeddings), guardrails, all agents

**Web Search:**
- Tavily API - General knowledge search fallback for Knowledge Agent
  - SDK/Client: `langchain-community.tools.tavily_search.TavilySearchResults`
  - Auth: `TAVILY_API_KEY`
  - Config: max_results=3 per query
  - Where used: `app/agents/knowledge_agent.py` (web_search tool)

**Secrets Management:**
- 1Password - Optional credential injection for API key storage (when `USE_1PASSWORD=true`)
  - SDK/Client: `onepassword-sdk` (Client, DesktopAuth)
  - Auth: Desktop authentication to local 1Password vault
  - Config: `OP_VAULT`, `OP_ITEM`, `OP_FIELD` env vars
  - Where used: `connectors/onepassword_connector.py`, invoked by `app/core/llm.py` at startup if enabled

## Data Storage

**Databases:**
- SQLite (persistent ops.db)
  - Purpose: Persistent logging of agent interactions (interaction_logs table)
  - Schema: Columns: id, timestamp, user_id, agent_used, interaction_type, summary, patterns, risk_level
  - Client: Python `sqlite3` standard library
  - Location: `ops.db` (project root, mounted in Docker volume)
  - Where used: `app/db/ops_db.py` (schema initialization and logging), `app/api/ops.py` (reads for insights)

- SQLite (in-memory mock_db)
  - Purpose: Mock account and transaction data for Customer Support Agent testing
  - Schema: Tables for accounts and transactions
  - Client: Python `sqlite3` standard library
  - Where used: `app/db/mock_db.py` (test fixture), `app/agents/customer_support_agent.py`
  - Note: Not persisted; seeded at runtime for each execution

**Vector Storage:**
- Chroma - Persistent vector database for RAG
  - Purpose: Store and retrieve embedded InfinitePay documentation
  - Collection: `infinitepay_docs`
  - Persist directory: `chroma_db/` (mounted volume in Docker)
  - Embeddings model: `models/text-embedding-004` (Google Generative AI)
  - Where used: `app/rag/retriever.py` (retrieval), `scripts/ingest.py` (population)
  - Initialization: Auto-populated on startup via `app/core/startup.py` if collection is empty

**File Storage:**
- Local filesystem only
  - Static HTML/CSS/JS: `app/static/` (served by FastAPI StaticFiles)
  - Chroma persistence: `chroma_db/` directory
  - SQLite files: `ops.db`

**Caching:**
- Python functools.lru_cache - In-memory caching of vectorstore and embeddings
  - Where used: `app/rag/retriever.py` (singleton Chroma instance via @lru_cache)

## Authentication & Identity

**Auth Provider:**
- Google Cloud - Multiple options
  - Option 1 (API key): `GEMINI_API_KEY` env var → direct API authentication
  - Option 2 (Service account): `GOOGLE_APPLICATION_CREDENTIALS` path → Vertex AI OAuth via service account JSON
  - Implementation: Conditional logic in `app/core/llm.py` to select auth method

- 1Password (optional) - Secrets retrieval
  - Desktop authentication to local account "QI Tech"
  - Integration name: "Agent Swarm Integration" v1.0.0
  - Used only if `USE_1PASSWORD=true`

- Custom guardrails - No user authentication required
  - System applies regex blocklist + Gemini LLM classification to all requests
  - No login/session management

## Monitoring & Observability

**Error Tracking:**
- None detected - No external error tracking service (Sentry, etc.)

**Logs:**
- Python logging module (`logging.basicConfig`)
  - Format: `%(asctime)s %(name)s %(levelname)s %(message)s`
  - Level: INFO
  - Output: stderr (default for FastAPI/Uvicorn)
  - Modules: All app modules log to named loggers (e.g., `app.core.llm`, `app.agents.risk_agent`)

**Metrics:**
- None detected - No external metrics service (Datadog, Prometheus, etc.)
- Internal aggregation: `/ops/insights` endpoint reads sqlite to compute counters

## CI/CD & Deployment

**Hosting:**
- Docker container deployment (self-hosted or cloud)
- No explicit PaaS integration detected (no Heroku, Railway, etc.)

**CI Pipeline:**
- None detected - No GitHub Actions, GitLab CI, or similar workflow files present

**Containerization:**
- Docker: `Dockerfile` (python:3.11-slim base)
- Docker Compose: `docker-compose.yml` for local orchestration
- Healthcheck: `GET /health` endpoint, 30s interval, 5s start grace, 10s timeout

## Environment Configuration

**Required env vars:**
- `GEMINI_API_KEY` - Google Gemini API key (or use GOOGLE_APPLICATION_CREDENTIALS)
- `TAVILY_API_KEY` - Tavily web search API key

**Optional env vars:**
- `GOOGLE_APPLICATION_CREDENTIALS` - Path to service account JSON for Vertex AI
- `GEMINI_MODEL` - LLM model name (default: `gemini-2.0-flash`)
- `USE_1PASSWORD` - Enable 1Password secret injection (default: false)
- `OP_VAULT` - 1Password vault name
- `OP_ITEM` - 1Password item name
- `OP_FIELD` - 1Password field name (default: `password`)

**Secrets location:**
- `.env` file in project root (loaded by `python-dotenv`)
- `.env.example` provided for reference (no secrets in example)
- 1Password vault (if `USE_1PASSWORD=true`)
- Docker Compose env_file: `.env` mounted at startup

## Webhooks & Callbacks

**Incoming:**
- None detected - All integrations are pull-based (API calls initiated by app)

**Outgoing:**
- None detected - No external webhooks or event callbacks sent

**Internal async task queue:**
- FastAPI `BackgroundTasks` used for async logging (`run_ops_intelligence` task)
- Triggered after every `/chat` response
- Decoupled from request/response cycle for performance

---

*Integration audit: 2026-04-17*
