import asyncio
import os
from functools import lru_cache

from langchain_core.language_models.chat_models import BaseChatModel


def _fetch_1password_key() -> str:
    from connectors.onepassword_connector import OnePasswordConnector
    vault = os.getenv("OP_VAULT", "")
    item = os.getenv("OP_ITEM", "")
    field = os.getenv("OP_FIELD", "password")
    return asyncio.run(OnePasswordConnector.get_secret(item, field, vault))


@lru_cache(maxsize=8)
def _build_llm(provider: str, model: str, api_key: str, temperature: float) -> BaseChatModel:
    """Cached LLM constructor — one instance per (provider, model, api_key, temperature)."""
    if provider == "groq":
        from langchain_groq import ChatGroq
        return ChatGroq(api_key=api_key, model=model, temperature=temperature)

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(
            api_key=api_key,
            model=model,
            temperature=temperature,
            max_retries=2,
            request_timeout=30,
            thinking_budget=512,
        )

    if provider == "vertex":
        from langchain_google_vertexai import ChatVertexAI
        return ChatVertexAI(
            model=model,
            temperature=temperature,
            max_retries=2,
            request_timeout=30,
        )

    raise RuntimeError(f"Unknown provider: {provider}")


def get_llm(temperature: float = 0.0) -> BaseChatModel:
    use_1password = os.getenv("USE_1PASSWORD", "false").lower() == "true"
    if use_1password:
        api_key = _fetch_1password_key()
        os.environ["GEMINI_API_KEY"] = api_key

    groq_api_key = os.getenv("GROQ_API_KEY", "")
    if groq_api_key:
        groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        return _build_llm("groq", groq_model, groq_api_key, temperature)

    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    api_key = os.getenv("GEMINI_API_KEY", "")
    google_creds = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")

    if api_key:
        return _build_llm("gemini", model, api_key, temperature)

    if google_creds:
        return _build_llm("vertex", model, google_creds, temperature)

    raise RuntimeError(
        "No LLM credentials found. Set GROQ_API_KEY for Groq, GEMINI_API_KEY for Gemini API, "
        "or GOOGLE_APPLICATION_CREDENTIALS for Vertex AI."
    )
