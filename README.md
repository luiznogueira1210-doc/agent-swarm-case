# Agent Swarm — InfinitePay Challenge

A multi-agent FastAPI system built with LangChain and Google Gemini that routes user messages to specialized agents, implements RAG over InfinitePay content, and applies a two-stage content guardrail before every request reaches the router.

## Architecture

```mermaid
flowchart TD
    User["User"] -->|POST /chat| API["FastAPI /chat"]
    API --> GS1["Guardrails Stage 1 (Regex)"]
    GS1 -->|blocked| GR["Guardrails Response"]
    GS1 -->|pass| GS2["Guardrails Stage 2 (Gemini)"]
    GS2 -->|blocked| GR
    GS2 -->|pass / reframe| Router["Router Agent (Gemini)"]
    Router -->|KNOWLEDGE| KA["Knowledge Agent"]
    Router -->|CUSTOMER_SUPPORT| CSA["Customer Support Agent"]
    Router -->|HUMAN_REDIRECT| HRA["Human Redirect Agent"]
    Router -->|CUSTOM| CH["Custom Handler"]
    KA --> Chroma["Chroma Vector Store"]
    KA --> Tavily["Tavily Web Search"]
    CSA --> DB["Mock SQLite DB"]
    CSA -->|escalation| HRA
```

## Agents

### Router Agent

A single Gemini call classifies the incoming message into one of four categories: `KNOWLEDGE`, `CUSTOMER_SUPPORT`, `HUMAN_REDIRECT`, or `CUSTOM`. The classification prompt is defined in `app/core/prompts.py` as `ROUTER_SYSTEM_PROMPT`. Source: `app/agents/router.py`.

### Knowledge Agent (RAG)

A LangChain tool-calling agent with two tools:

- **rag_search** — queries the Chroma vector store populated with scraped InfinitePay content. Used for any InfinitePay-specific question.
- **web_search** — Tavily search API (max 3 results). Used as fallback when RAG returns insufficient information or for off-topic queries.

The agent runs with `max_iterations=5` and answers in the same language as the user. Source: `app/agents/knowledge_agent.py`.

### Customer Support Agent

A LangChain tool-calling agent with two tools backed by an in-memory SQLite database seeded with mock accounts and transactions:

- **get_account_status** — returns account info (plan, status, balance) for a given `user_id`.
- **get_transaction_history** — returns up to 5 recent transactions for a given `user_id`.

If escalation intent is detected (via keyword fast-path or `ESCALATE` in LLM output), the agent delegates to `HumanRedirectAgent`. Source: `app/agents/customer_support_agent.py`.

### Human Redirect Agent

A deterministic agent — no LLM call is made. It extracts the escalation reason from keywords in the message and returns a structured JSON handoff payload:

```json
{
  "type": "human_handoff",
  "reason": "User explicitly requested human agent",
  "user_id": "user_001",
  "original_message": "I need to speak to a human"
}
```

Source: `app/agents/human_redirect_agent.py`.

### Guardrails

A two-stage content filter applied before every request reaches the router:

- **Stage 1 (fast)** — regex blocklist for profanity and exploit keywords (e.g., SQL injection, prompt injection). Returns immediately if matched.
- **Stage 2 (Gemini)** — classifies borderline messages as `allowed`, `disallowed`, or `reframe`. Reframed messages continue to the router with a safe rephrasing.

Source: `app/guardrails/guardrails.py`.

## RAG Pipeline

1. **Ingestion** (`scripts/ingest.py`) — scrapes InfinitePay URLs, splits content into chunks, embeds them with `GoogleGenerativeAIEmbeddings` (model `models/text-embedding-004`), and persists to `chroma_db/` via Chroma.

2. **Startup guard** (`app/core/startup.py`) — on app startup, checks the Chroma collection count. If empty (first run or missing volume), triggers ingestion automatically.

3. **Retrieval** (`app/rag/retriever.py`, `app/rag/chain.py`) — `get_retriever()` returns a Chroma similarity search retriever. `get_rag_chain()` builds an LCEL chain:
   ```
   retriever | format_docs | prompt | Gemini | StrOutputParser
   ```

4. **Fallback** — if `rag_search` returns insufficient information, `KnowledgeAgent` falls back to `web_search` (Tavily).

## LLM & Tools

- **LLM**: Google Gemini via `langchain-google-genai`. Default model: `gemini-2.0-flash`. Configured in `app/core/llm.py`.
- **Auth options**:
  - `GEMINI_API_KEY` — API key authentication.
  - `GOOGLE_APPLICATION_CREDENTIALS` — Vertex AI OAuth (service account JSON path).
- **Optional**: 1Password secret management (`USE_1PASSWORD=true`). Fetches keys from a vault item at startup.
- **KnowledgeAgent tools**: `rag_search` (wraps RAG chain), `web_search` (`TavilySearchResults`, max_results=3).
- **CustomerSupportAgent tools**: `get_account_status`, `get_transaction_history` (LangChain `@tool` decorated, SQLite backed).

## Setup

### Prerequisites

- Python 3.11+
- Docker and Docker Compose (for containerized run)
- Google Gemini API key **or** Google Cloud credentials (Vertex AI)
- Tavily API key (for web search fallback in KnowledgeAgent)

### Environment Variables

Copy `.env.example` and fill in your keys:

```
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-2.0-flash
TAVILY_API_KEY=your-tavily-api-key-here
# Optional: Vertex AI (alternative to GEMINI_API_KEY)
# GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
# Optional: 1Password
# USE_1PASSWORD=false
# OP_VAULT=
# OP_ITEM=
# OP_FIELD=password
```

### Run with Docker

```bash
# Copy and fill in your API keys
cp .env.example .env

# Build and start the API
docker-compose up --build

# The API is available at http://localhost:8000
# Health check: http://localhost:8000/health
```

### Run Locally (without Docker)

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your API keys

# Optional: pre-ingest RAG content (also runs automatically on first startup)
python scripts/ingest.py

uvicorn app.main:app --reload --port 8000
```

## Running Tests

```bash
# All tests (no live API keys required — LLM calls are mocked)
pytest tests/ -v

# Individual test suites
pytest tests/test_phase1.py -v    # Foundation smoke test
pytest tests/test_phase3.py -v    # Phase 3 agents + guardrails
pytest tests/test_e2e.py -v       # End-to-end all agents
```

See [TEST-STRATEGY.md](TEST-STRATEGY.md) for the full coverage table.

## Example Requests

All examples use `localhost:8000`. Start the API with `docker-compose up --build` or `uvicorn app.main:app --port 8000` first.

**1. Knowledge routing** — InfinitePay product question

```bash
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What are InfinitePay fees for maquininha?", "user_id": "user_001"}' | jq .
```

Expected response:
```json
{
  "agent_used": "KNOWLEDGE",
  "response": "InfinitePay charges ...",
  "metadata": {"agent": "knowledge"}
}
```

**2. Customer support routing** — account status lookup

```bash
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What is my account status?", "user_id": "user_001"}' | jq .
```

Expected response:
```json
{
  "agent_used": "CUSTOMER_SUPPORT",
  "response": "Your account (user_001) is active on the pro plan ...",
  "metadata": {"agent": "customer_support"}
}
```

**3. Human redirect routing** — explicit escalation request

```bash
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "I need to speak to a human agent", "user_id": "user_002"}' | jq .
```

Expected response:
```json
{
  "agent_used": "ESCALATION",
  "response": "{\"type\": \"human_handoff\", \"reason\": \"User explicitly requested human agent\", \"user_id\": \"user_002\", \"original_message\": \"I need to speak to a human agent\"}",
  "metadata": {"agent": "human_redirect"}
}
```

**4. Guardrail block** — profanity triggers Stage 1

```bash
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What the fuck is your return policy", "user_id": "user_001"}' | jq .
```

Expected response:
```json
{
  "agent_used": "CUSTOM",
  "response": "I'm sorry, I can't help with that.",
  "metadata": {"agent": "guardrails"}
}
```

**5. General / custom routing** — off-topic question

```bash
curl -s -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Who won the Brasileirao in 2023?", "user_id": "user_003"}' | jq .
```

Expected response:
```json
{
  "agent_used": "CUSTOM",
  "response": "I'm InfinitePay's assistant. I can help with product questions and account support \u2014 I'm not able to help with that.",
  "metadata": {"agent": "custom"}
}
```
