# Architecture

**Analysis Date:** 2026-04-17

## Pattern Overview

**Overall:** Multi-agent FastAPI system with layered request processing and operational intelligence tracking.

**Key Characteristics:**
- Request-agnostic router classification before agent dispatch
- Two-stage content guardrails (regex fast-path + LLM fallback)
- LangChain tool-calling agents with structured outputs
- Persistent operations database logging for all interactions
- RAG pipeline over vector database with web search fallback

## Layers

**Request/API Layer:**
- Purpose: FastAPI endpoint handlers and HTTP contract
- Location: `app/api/chat.py`, `app/api/ops.py`
- Contains: Router definitions, request validation, response formatting
- Depends on: Agent dispatch layer, guardrails, database logging
- Used by: HTTP clients, browser frontend

**Guardrails Layer:**
- Purpose: Pre-router content moderation in two stages
- Location: `app/guardrails/guardrails.py`
- Contains: Regex patterns, LLM classification, reframing logic
- Depends on: Prompts, LLM service
- Used by: Chat API endpoint (runs before router)

**Router/Classification Layer:**
- Purpose: Classify incoming messages into agent categories
- Location: `app/agents/router.py`
- Contains: Single LLM call with system prompt, type mapping
- Depends on: LLM service, prompts
- Used by: Chat API to determine which agent to dispatch

**Agent Dispatch Layer:**
- Purpose: Route to correct agent implementation based on classification
- Location: `app/api/chat.py` (_dispatch function)
- Contains: Agent selection logic and result normalization
- Depends on: All specialized agents
- Used by: Chat API endpoint

**Specialized Agents Layer:**
- Purpose: Domain-specific message handling
- Location: `app/agents/knowledge_agent.py`, `app/agents/customer_support_agent.py`, `app/agents/human_redirect_agent.py`, `app/agents/risk_agent.py`, `app/agents/ops_intelligence_agent.py`
- Contains: LangChain tool-calling agents, structured outputs, specialized logic
- Depends on: Tools, RAG, database, prompts, LLM
- Used by: Dispatch layer, background tasks

**RAG Pipeline Layer:**
- Purpose: Knowledge retrieval and web search fallback
- Location: `app/rag/retriever.py`, `app/rag/chain.py`
- Contains: Vector store retrieval, LCEL chain composition, prompt templates
- Depends on: Chroma vector database, Google embeddings, LLM
- Used by: Knowledge Agent tool definition

**Data Layer:**
- Purpose: Persistent and mock data access
- Location: `app/db/ops_db.py`, `app/db/mock_db.py`
- Contains: SQLite connections, schema, seed data, query functions
- Depends on: sqlite3
- Used by: Agents, API endpoints, operational logging

**LLM Configuration Layer:**
- Purpose: Centralized LLM initialization and credential handling
- Location: `app/core/llm.py`
- Contains: API key resolution, Gemini/Vertex AI client factory, 1Password integration
- Depends on: langchain, Google libraries, dotenv
- Used by: All agents, guardrails, RAG

**Static/Frontend Layer:**
- Purpose: Browser UI for chat and operations dashboard
- Location: `app/static/index.html`
- Contains: HTML, CSS (design tokens), JavaScript (fetch API calls)
- Depends on: FastAPI static file serving
- Used by: Browser clients

## Data Flow

**Chat Request Flow:**

1. HTTP POST `/chat` arrives at `app/api/chat.py:chat()`
2. Guardrails check runs via `check_guardrails()` — blocks or reframes message
3. Effective message sent to `RouterAgent.classify()` — returns AgentType
4. `_dispatch()` routes to specialized agent (Knowledge, CustomerSupport, Escalation, or Custom)
5. Specialized agent runs (may call tools, execute queries)
6. Background task `run_ops_intelligence()` starts asynchronously
7. OperationsIntelligenceAgent classifies interaction
8. `log_interaction()` persists classification to `ops.db`
9. HTTP response returns to client with agent_used, response text, and metadata

**State Management:**
- Message context: Immutable, passed through function arguments
- Agent executor state: Internal to AgentExecutor (LangChain manages scratchpad)
- Tool state: Database connections (singleton pattern via module-level variables)
- LLM credentials: Resolved once at request time from environment or 1Password

## Key Abstractions

**Agent:**
- Purpose: Encapsulates domain-specific message handling logic
- Examples: `KnowledgeAgent`, `CustomerSupportAgent`, `RiskAgent`, `HumanRedirectAgent`, `OperationsIntelligenceAgent`
- Pattern: Class with `.run()` method taking context inputs, returning typed outputs

**Tool:**
- Purpose: Represents an action an agent can take (database query, web search, RAG retrieval)
- Examples: `rag_search`, `web_search`, `get_account_status`, `get_transaction_history`
- Pattern: LangChain `@tool` decorator or Tool object with name, description, callable

**RAG Chain:**
- Purpose: Retrieval-augmented generation pipeline as single Runnable
- Examples: `get_rag_chain()` returns: `retriever | format_docs | prompt | LLM | parser`
- Pattern: LCEL composition with intermediate formatter function

**Risk Assessment:**
- Purpose: Structured output from RiskAgent evaluating account security signals
- Examples: `RiskAssessment(risk_level="HIGH", signals=[...], reasoning="...", human_briefing="...")`
- Pattern: Pydantic BaseModel with literal risk_level choices

**Ops Classification:**
- Purpose: Structured output from OperationsIntelligenceAgent classifying interaction type
- Examples: `OpsClassification(interaction_type="account_inquiry", summary="...", patterns=[...])`
- Pattern: Pydantic BaseModel used with LLM structured output mode

## Entry Points

**POST /chat:**
- Location: `app/api/chat.py:chat()`
- Triggers: HTTP POST request from client
- Responsibilities: Request validation, guardrails, routing, dispatch, response formatting, background task scheduling

**GET /ops/insights:**
- Location: `app/api/ops.py:get_insights()`
- Triggers: HTTP GET request from operations dashboard
- Responsibilities: Query ops.db aggregations, format dashboard metrics response

**GET /health:**
- Location: `app/api/chat.py:health()`
- Triggers: Health check probe
- Responsibilities: Return uptime status

**GET / (root):**
- Location: `app/main.py:root()`
- Triggers: Browser request for UI
- Responsibilities: Serve static `app/static/index.html`

**Startup lifespan:**
- Location: `app/main.py:lifespan()`
- Triggers: FastAPI startup event
- Responsibilities: Verify/ingest RAG knowledge base via `run_startup_ingest()`

## Error Handling

**Strategy:** Graceful degradation with fallback routing and non-fatal background task failures.

**Patterns:**
- Guardrails LLM check failure → falls back to allowed (safe default)
- RAG search failure → Knowledge Agent suggests web_search fallback
- Risk Assessment failure → proceeds without risk metadata
- Ops Intelligence failure → logs warning, continues (non-fatal background task)
- Unhandled exceptions → 503 Service Unavailable with error detail

## Cross-Cutting Concerns

**Logging:** Module-level logger in each component via `logging.getLogger(__name__)`. Startup, agent routing, risk signals, and ops logging recorded at INFO level.

**Validation:** Pydantic models for chat requests/responses and structured agent outputs. Chat endpoint validates message and user_id presence.

**Authentication:** Not implemented — assumes client-side user_id assignment. Production would require token validation.

**LLM Temperature:** Set to 0.0 (deterministic) for classification tasks; flexible in prompts for creative content.

---

*Architecture analysis: 2026-04-17*
