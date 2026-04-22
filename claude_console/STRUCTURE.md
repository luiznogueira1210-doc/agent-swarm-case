# Codebase Structure

**Analysis Date:** 2026-04-17

## Directory Layout

```
agent_swarm_case/
├── app/                          # Main application package
│   ├── main.py                   # FastAPI app initialization and lifespan
│   ├── static/                   # Browser UI assets
│   │   └── index.html            # Single-page application (chat + ops dashboard)
│   ├── api/                      # HTTP endpoint handlers
│   │   ├── chat.py               # POST /chat, GET /health
│   │   └── ops.py                # GET /ops/insights
│   ├── agents/                   # Specialized agent implementations
│   │   ├── router.py             # Message classifier (KNOWLEDGE, CUSTOMER_SUPPORT, ESCALATION, CUSTOM)
│   │   ├── knowledge_agent.py    # RAG + web search
│   │   ├── customer_support_agent.py  # Account/transaction lookups with escalation
│   │   ├── human_redirect_agent.py    # Deterministic human handoff
│   │   ├── risk_agent.py         # Fraud/risk signal evaluator
│   │   └── ops_intelligence_agent.py  # Interaction classifier for ops logging
│   ├── guardrails/               # Content moderation
│   │   └── guardrails.py         # Two-stage filter (regex + LLM classification)
│   ├── rag/                      # Retrieval-augmented generation
│   │   ├── retriever.py          # Chroma vector store singleton
│   │   └── chain.py              # LCEL retrieval chain (retriever | prompt | LLM | parser)
│   ├── db/                       # Data layer
│   │   ├── ops_db.py             # Persistent operations interaction logs (SQLite)
│   │   └── mock_db.py            # In-memory customer account/transaction seeding
│   ├── core/                     # Shared configuration and initialization
│   │   ├── llm.py                # LLM client factory (Gemini API, Vertex AI, 1Password)
│   │   ├── prompts.py            # System prompts for all agents
│   │   └── startup.py            # RAG ingestion on startup
│   └── schemas/                  # Pydantic models
│       └── chat.py               # AgentType, ChatRequest, ChatResponse
├── tests/                        # Test suites
│   ├── test_phase1.py            # Foundation tests (guardrails, router)
│   ├── test_phase2.py            # Agent integration tests
│   ├── test_phase3.py            # Risk agent + ops intelligence tests
│   ├── test_phase3_ops.py        # Operations database tests
│   ├── test_phase3_ops_frontend.py  # Frontend dashboard tests
│   ├── test_e2e.py               # End-to-end multi-agent flows
│   └── test_knowledge_agent.py   # Knowledge agent specific tests
├── scripts/                      # Utility scripts
│   └── ingest.py                 # RAG knowledge base ingestion from URLs
├── connectors/                   # External service integrations
│   └── onepassword_connector.py  # 1Password secret retrieval
├── chroma_db/                    # Vector store persistence directory (generated)
│   └── d6699c57-e2e8-429c.../   # Chroma collection data
├── docker-compose.yml            # Docker Compose configuration
├── Dockerfile                    # Container image definition
├── requirements.txt              # Python dependencies
├── requirements-dev.txt          # Development dependencies
├── pytest.ini                    # pytest configuration
├── .env.example                  # Environment variables template
├── .env                          # Local environment (git-ignored)
├── .gitignore                    # Git exclusions
├── README.md                     # Project documentation
├── TEST-STRATEGY.md              # Testing coverage guide
└── ops.db                        # SQLite persistent ops database (generated)
```

## Directory Purposes

**app/:**
- Purpose: Main application source code
- Contains: FastAPI app, agents, API endpoints, database, RAG pipeline
- Key files: `main.py` (entry point), `api/chat.py` (primary endpoint)

**app/api/:**
- Purpose: HTTP endpoint definitions
- Contains: Route handlers, request/response formatting
- Key files: `chat.py` (request handler, dispatch logic), `ops.py` (analytics queries)

**app/agents/:**
- Purpose: Domain-specific agent implementations
- Contains: LangChain agents, tool definitions, agent logic
- Key files: `router.py` (classifier), `knowledge_agent.py` (RAG), `customer_support_agent.py` (account lookups)

**app/guardrails/:**
- Purpose: Content moderation before routing
- Contains: Regex patterns, LLM classification
- Key files: `guardrails.py` (two-stage filter)

**app/rag/:**
- Purpose: Knowledge base retrieval pipeline
- Contains: Vector store access, LCEL chain composition
- Key files: `retriever.py` (Chroma singleton), `chain.py` (LCEL composition)

**app/db/:**
- Purpose: Database access layer
- Contains: SQLite connections, schema, seed data
- Key files: `ops_db.py` (persistent logs), `mock_db.py` (in-memory seed)

**app/core/:**
- Purpose: Shared configuration and initialization
- Contains: LLM factory, prompts, startup hooks
- Key files: `llm.py` (LLM client), `prompts.py` (all system prompts)

**app/schemas/:**
- Purpose: Pydantic data models
- Contains: Request/response contracts, enums
- Key files: `chat.py` (ChatRequest, ChatResponse, AgentType enum)

**app/static/:**
- Purpose: Browser UI assets
- Contains: Single HTML file with embedded CSS and JavaScript
- Key files: `index.html` (chat interface, operations dashboard)

**tests/:**
- Purpose: Test suite organized by phase/feature
- Contains: pytest test files with LLM mocking
- Key files: `test_phase1.py` (smoke), `test_e2e.py` (full flows)

**scripts/:**
- Purpose: Standalone utility scripts
- Contains: Data ingestion, maintenance tasks
- Key files: `ingest.py` (RAG knowledge base population)

**connectors/:**
- Purpose: External service client wrappers
- Contains: Third-party API integrations
- Key files: `onepassword_connector.py` (secret retrieval)

**chroma_db/:**
- Purpose: Vector store persistence
- Contains: Embedded Chroma collection data
- Generated: Yes (created on ingestion)
- Committed: No (git-ignored)

## Key File Locations

**Entry Points:**
- `app/main.py`: FastAPI app creation, lifespan hooks, route mounting
- `app/api/chat.py`: POST /chat handler (primary user interaction)
- `app/api/ops.py`: GET /ops/insights handler (dashboard data)

**Configuration:**
- `app/core/llm.py`: LLM client initialization with credential resolution
- `app/core/prompts.py`: All system prompts for agents and guardrails
- `app/core/startup.py`: RAG ingestion trigger on app startup

**Core Logic:**
- `app/agents/router.py`: Message classification (4-way routing)
- `app/guardrails/guardrails.py`: Two-stage content moderation
- `app/agents/customer_support_agent.py`: Account lookups with risk evaluation

**Testing:**
- `tests/test_phase1.py`: Foundation guardrails and router tests
- `tests/test_e2e.py`: Full multi-agent interaction flows

## Naming Conventions

**Files:**
- Agent files: `[agent_name]_agent.py` (e.g., `knowledge_agent.py`)
- Database files: `[db_type]_db.py` (e.g., `ops_db.py`)
- API routers: Route prefix stripped (e.g., `chat.py` for `/chat` routes)
- Test files: `test_[phase/feature].py` (e.g., `test_phase1.py`)

**Directories:**
- Functional: lowercase, plural or singular noun (e.g., `agents`, `guardrails`, `rag`, `db`, `core`)
- Package markers: `__init__.py` in every directory containing importable code

**Classes:**
- Agent classes: `[Domain]Agent` (e.g., `KnowledgeAgent`, `CustomerSupportAgent`)
- Configuration: `[Name]Config` or module-level constants
- Models: `[Name]` (e.g., `ChatRequest`, `RiskAssessment`, `OpsClassification`)

**Functions:**
- Module-level exports: `get_[resource]()` (e.g., `get_llm()`, `get_retriever()`)
- Internal helpers: `_[name]()` with leading underscore (e.g., `_regex_check()`, `_dispatch()`)
- Agent main entry: `.run(...)` method on agent classes

## Where to Add New Code

**New Feature (e.g., a new agent type):**
- Primary code: `app/agents/[feature]_agent.py` — define class with `.run()` method
- Registration: Add case to `_RAW_TO_AGENT_TYPE` mapping in `app/agents/router.py`
- Prompt: Add system prompt to `app/core/prompts.py`
- Dispatch: Add agent instantiation to `_dispatch()` in `app/api/chat.py`
- Tests: `tests/test_[feature].py` — follow pattern from `test_phase1.py` (mock LLM responses)

**New Tool (e.g., for Knowledge Agent):**
- Tool definition: Either as `@tool` decorator in agent file or Tool object
- Tool description: Include in docstring — agents use description for planning
- Error handling: Wrap in try-except with graceful fallback message

**New API Endpoint (e.g., GET /stats):**
- Handler: `app/api/[router_name].py` — create RouterInstance and `@router.get()` function
- Registration: Import and include router in `app/main.py`: `app.include_router()`
- Database query: Use singleton connection from `app/db/` module

**New Database Table:**
- Schema: Add CREATE TABLE to `_create_schema()` in appropriate `app/db/[db_type].py`
- Access: Provide module-level function (e.g., `insert_record()`, `query_records()`)
- Singleton connection: Use module-level `_conn` variable initialized on first import

**Utilities/Helpers:**
- Shared helpers: `app/core/` (prompts, llm, startup) or dedicated module under `app/`
- Import: Use relative imports within `app/` (e.g., `from app.core.llm import get_llm`)

## Special Directories

**chroma_db/:**
- Purpose: Persistent vector store data
- Generated: Yes (created by `scripts/ingest.py`)
- Committed: No (git-ignored, regenerated on every image build)

**ops.db:**
- Purpose: Persistent SQLite operations database
- Generated: Yes (created on first run via `app/db/ops_db.py`)
- Committed: Yes (tracked in git for test reproducibility and demo data)

**.env:**
- Purpose: Local environment variables (secrets, API keys)
- Generated: No (copy from `.env.example`)
- Committed: No (git-ignored for security)

**tests/__pycache__/, app/__pycache__/, etc.:**
- Purpose: Python bytecode cache
- Generated: Yes (created during test/import)
- Committed: No (git-ignored)

---

*Structure analysis: 2026-04-17*
