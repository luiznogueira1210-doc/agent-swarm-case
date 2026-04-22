# Technology Stack

**Analysis Date:** 2026-04-17

## Languages

**Primary:**
- Python 3.11 - Backend API, agents, RAG pipeline, guardrails

## Runtime

**Environment:**
- Python 3.11 (slim Docker image)

**Package Manager:**
- pip
- Lockfile: Not present (using requirements.txt for pinning)

## Frameworks

**Core:**
- FastAPI 0.x - REST API framework serving `/chat` and `/ops` endpoints
- Uvicorn with standard extras - ASGI server (host 0.0.0.0, port 8000)

**Agent & LLM:**
- LangChain - Agent orchestration framework (core, community, classic packages)
- LangChain Google GenAI - Google Gemini integration via tool-calling agents
- LangChain Chroma - Vector store integration for RAG

**Search & RAG:**
- Chromadb - Persistent vector database for embeddings (stored in `chroma_db/` volume)
- Tavily - Web search API for Knowledge Agent fallback

**Testing:**
- pytest - Test runner
- pytest-asyncio - Async test support
- httpx - HTTP client for testing

**Build/Dev:**
- Docker & Docker Compose - Containerization and orchestration
- Python-dotenv - Environment variable loading from `.env`

## Key Dependencies

**Critical:**
- `fastapi` - REST API framework and request routing
- `langchain`, `langchain-core`, `langchain-classic` - Agent framework foundation
- `langchain-google-genai` - Google Gemini API client (LLM backbone)
- `langchain-chroma`, `chromadb` - Vector database for RAG system
- `pydantic>=2` - Data validation and schema definition

**Infrastructure:**
- `uvicorn[standard]` - ASGI server with standard extensions
- `aiofiles` - Async file I/O for static file serving
- `python-dotenv` - Environment configuration management
- `beautifulsoup4` - HTML parsing for content ingestion (scripts/ingest.py)

**Integration & Search:**
- `langchain-community` - Community tools including TavilySearchResults
- `tavily-python` - Tavily search API (web search capability)
- `requests` - HTTP client (fallback for external calls)
- `httpx` - Async HTTP client
- `google-generativeai` - Direct Google Generative AI SDK access

**Secrets & Auth:**
- `onepassword-sdk` - Optional 1Password credential retrieval for secrets management
- No explicit auth library required; LLM clients handle OAuth internally via `GOOGLE_APPLICATION_CREDENTIALS`

## Configuration

**Environment:**
- `.env` file loads configuration at runtime via `python-dotenv`
- Critical env vars:
  - `GEMINI_API_KEY` - Google Gemini API key (for direct API access)
  - `GOOGLE_APPLICATION_CREDENTIALS` - Path to Google service account JSON (for Vertex AI OAuth)
  - `GEMINI_MODEL` - LLM model name (default: `gemini-2.0-flash`)
  - `TAVILY_API_KEY` - Tavily web search API key
  - `USE_1PASSWORD` - Boolean to enable 1Password secret retrieval (default: false)
  - `OP_VAULT`, `OP_ITEM`, `OP_FIELD` - 1Password credentials for secret injection

**Build:**
- `Dockerfile` - Multi-stage build with pip dependencies and healthcheck
- `docker-compose.yml` - Service definition with environment variable mapping
- `requirements.txt` - Pinned production dependencies
- `requirements-dev.txt` - Development dependencies (pytest, pytest-asyncio, httpx)

## Platform Requirements

**Development:**
- Python 3.11+
- pip package manager
- Local filesystem or Docker for running services

**Production:**
- Docker container (python:3.11-slim base)
- Environment variables for API keys and secrets (GEMINI_API_KEY, TAVILY_API_KEY, etc.)
- Persistent volume for Chroma vector database (`chroma_db/`)
- Port 8000 exposed for HTTP API
- Health endpoint: `GET /health` (checked by Docker HEALTHCHECK every 30s)

**Deployment:**
- Docker Compose or Kubernetes-compatible container runtime
- No external database required (SQLite ops.db stored locally)
- Chroma vector database persisted to mounted volume

---

*Stack analysis: 2026-04-17*
