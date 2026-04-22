# Coding Conventions

**Analysis Date:** 2026-04-17

## Naming Patterns

**Files:**
- Module files (agents, core): lowercase with underscores (`knowledge_agent.py`, `customer_support_agent.py`)
- Schema/model files: lowercase (`chat.py` in `schemas/`)
- Database modules: lowercase with explicit purpose (`mock_db.py`, `ops_db.py`)
- Test files: `test_` prefix with feature/phase name (`test_phase1.py`, `test_knowledge_agent.py`)

**Functions:**
- Private/internal functions: leading underscore (`_dispatch()`, `_build_executor()`, `_rag_search()`)
- Public functions: snake_case (`get_llm()`, `run()`, `get_account_status()`)
- Tool functions decorated with `@tool`: snake_case (`get_account_status`, `get_transaction_history`)
- Async functions: same naming as sync, marked with `async` keyword

**Variables:**
- Constants (module-level): UPPER_CASE with underscores (`_ESCALATION_KEYWORDS`, `_PROFANITY_PATTERNS`)
- Instance attributes: snake_case (`self._executor`, `self._llm`)
- Loop/temporary variables: lowercase descriptive names (`row`, `result`, `mock_executor`)
- Collections: plural names where appropriate (`tools`, `messages`, `accounts`)

**Types:**
- Pydantic models: PascalCase (`ChatRequest`, `ChatResponse`, `AgentType`, `RiskAssessment`, `GuardrailResult`)
- Enums: PascalCase with UPPER_CASE values (`AgentType.KNOWLEDGE`, `AgentType.CUSTOMER_SUPPORT`)
- Type hints: use modern syntax with `|` for unions (`dict | str`, `str | None`)
- Literal types for status values: `Literal["LOW", "MEDIUM", "HIGH"]`

## Code Style

**Formatting:**
- No explicit linter/formatter detected; code follows PEP 8 conventions
- 4-space indentation throughout
- Line length appears comfortable (not enforced but generally under 100 chars)
- Imports organized: standard library, third-party, local (app imports)

**Linting:**
- No linting config file detected (`.eslintrc`, `.pylintrc` absent)
- Code assumes manual convention adherence

**Docstrings:**
- Module-level docstrings: triple quotes with concise description and usage examples
- Example in `app/agents/knowledge_agent.py`:
  ```python
  """
  app/agents/knowledge_agent.py — Knowledge Agent with RAG + Tavily web search.

  Tools:
      rag_search   — queries Chroma collection (InfinitePay-specific questions)
      web_search   — Tavily (general/off-topic queries)

  Usage:
      agent = KnowledgeAgent()
      response: str = agent.run("What are InfinitePay's fees for maquininha?")
  """
  ```
- Function docstrings: single-line or brief multi-line with Args/Returns when needed
- Example in `app/agents/risk_agent.py`:
  ```python
  def run(
      self,
      user_id: str,
      account_data: dict,
      transaction_data: list,
      original_message: str,
  ) -> RiskAssessment:
      """
      Evaluate fraud/risk signals for a user.

      Returns a RiskAssessment with risk_level LOW/MEDIUM/HIGH.
      """
  ```

## Import Organization

**Order:**
1. Standard library (`import logging`, `import json`, `from contextlib import ...`)
2. Third-party packages (`from fastapi import ...`, `from pydantic import ...`, `from langchain_*`)
3. Local app modules (`from app.api.chat import ...`, `from app.core.llm import ...`)

**Patterns:**
- Use `from X import Y` for specific imports; avoid star imports
- Conditional/lazy imports used in functions when optional or to avoid circular deps:
  ```python
  if agent_type == AgentType.KNOWLEDGE:
      from app.agents.knowledge_agent import KnowledgeAgent
      return KnowledgeAgent().run(message), "knowledge", None
  ```
- Type imports: `from __future__ import annotations` enables string-based forward references

**Path Aliases:**
- No path aliases detected; all imports use absolute paths from `app/` root

## Error Handling

**Patterns:**
- Generic `try/except Exception` with logging to logger
  ```python
  try:
      # operation
  except Exception as exc:
      logger.error("Context: %s", exc)
      return fallback_value_or_raise()
  ```
- Exceptions logged with context (user_id, agent name, operation type)
- Graceful degradation: agents return error strings instead of raising
  ```python
  except Exception as exc:
      logger.error("KnowledgeAgent.run failed: %s", exc)
      return "I encountered an error while processing your request. Please try again or contact support."
  ```
- LLM failures: default to safe/escalation paths
  ```python
  except Exception:
      return AgentType.ESCALATION  # in RouterAgent.classify()
  ```
- Guardrails failures: default to allowed (permissive)
  ```python
  except Exception as exc:
      logger.warning("Guardrails LLM check failed, defaulting to allowed: %s", exc)
      return GuardrailResult(blocked=False)
  ```

**HTTPException Usage:**
- FastAPI endpoints raise `HTTPException` with explicit status codes
  ```python
  raise HTTPException(
      status_code=503,
      detail={"error": "Service temporarily unavailable", "message": str(e)},
  )
  ```

**Validation:**
- Pydantic models validate request payloads; invalid requests return 422 automatically
- Manual validation used for enum mappings:
  ```python
  _RAW_TO_AGENT_TYPE = {
      "KNOWLEDGE": AgentType.KNOWLEDGE,
      "CUSTOMER_SUPPORT": AgentType.CUSTOMER_SUPPORT,
      # ...
  }
  return _RAW_TO_AGENT_TYPE.get(raw, AgentType.ESCALATION)
  ```

## Logging

**Framework:** Python's built-in `logging` module

**Patterns:**
- Module-level logger: `logger = logging.getLogger(__name__)`
- Logged at appropriate levels:
  - `INFO`: startup/shutdown, normal flow decisions (`logger.info("Starting up — checking knowledge base...")`)
  - `WARNING`: recoverable errors, fallbacks (`logger.warning("rag_search failed: %s", exc)`)
  - `ERROR`: failures that affect user response (`logger.error("Chat endpoint error: %s", e)`)

**Format (configured in `app/main.py`):**
```python
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
```

**Examples:**
- `logger.info("Guardrails stage-1 block: %s", regex_result.reason)`
- `logger.info("RiskAgent: user=%s risk_level=%s signals=%s", user_id, assessment.risk_level, assessment.signals)`
- `logger.error("KnowledgeAgent.run failed: %s", exc)`

## Comments

**When to Comment:**
- Complex regex patterns (e.g., profanity blocklist in `guardrails.py`)
- Stage divisions (e.g., `# Stage 1: Regex blocklist`, `# Stage 2: LLM classification`)
- Intent-clarifying comments for non-obvious logic
  ```python
  # Fast-path: keyword-based escalation check before LLM call
  msg_lower = message.lower()
  ```

**JSDoc/TSDoc:**
- Not applicable (Python codebase); docstrings used instead

## Function Design

**Size:**
- Functions aim for single responsibility; most under 50 lines
- Agents' `run()` methods larger due to orchestration logic (e.g., `customer_support_agent.py` run() ~42 lines)
- Async context manager (`lifespan()`) kept minimal

**Parameters:**
- Use keyword-only arguments for clarity in long function calls
  ```python
  def log_interaction(
      *,
      user_id: str,
      agent_used: str,
      interaction_type: str,
      summary: str,
      patterns: list,
      risk_level,
  ) -> None:
  ```
- Type hints on all parameters
- Default values used sparingly (e.g., `limit: int = 5` in `get_transaction_history`)

**Return Values:**
- Explicit return type hints on all functions
- Union types used for multi-return scenarios: `def run(self, message: str, user_id: str) -> dict | str:`
- Structured returns (Pydantic models) for complex data: `RiskAssessment`, `GuardrailResult`

## Module Design

**Exports:**
- No explicit `__all__` declarations observed
- Agents/tools export their main classes and `@tool` functions implicitly
- Constants (prompts) exported from `app/core/prompts.py`

**Barrel Files:**
- `__init__.py` files present but mostly empty; no star imports
- Example: `app/schemas/__init__.py` is empty; imports use direct path

## Class Design

**Patterns:**
- Agent classes: single `run()` method, optional `_build_executor()` helper
  ```python
  class KnowledgeAgent:
      def __init__(self) -> None:
          self._executor: AgentExecutor | None = None

      def _build_executor(self) -> AgentExecutor:
          # ... build logic ...

      def run(self, message: str) -> str:
          # ... invoke executor ...
  ```
- Tool decorators used with LangChain: `@tool` decorator on functions
- Pydantic BaseModel for schemas: `model_config = ConfigDict(...)` for customization

## Configuration & Environment

**Environment Variables:**
- Loaded via `python-dotenv` in `app/core/llm.py`: `load_dotenv()`
- Used for:
  - `GEMINI_API_KEY`, `GOOGLE_APPLICATION_CREDENTIALS`: LLM credentials
  - `USE_1PASSWORD`: enable 1Password vault integration
  - `TAVILY_API_KEY`: web search API key
  - Other keys per 1Password config: `OP_VAULT`, `OP_ITEM`, `OP_FIELD`

**Conditional Imports:**
- LLM provider selected at runtime based on env vars
  ```python
  if api_key:
      from langchain_google_genai import ChatGoogleGenerativeAI
      return ChatGoogleGenerativeAI(...)
  if google_creds:
      from langchain_google_vertexai import ChatVertexAI
      return ChatVertexAI(...)
  ```

---

*Convention analysis: 2026-04-17*
