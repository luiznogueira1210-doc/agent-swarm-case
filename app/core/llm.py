import asyncio
import os

from dotenv import load_dotenv
from langchain_core.language_models.chat_models import BaseChatModel

from connectors.onepassword_connector import OnePasswordConnector

load_dotenv()


def _fetch_1password_key() -> str:
    vault = os.getenv("OP_VAULT", "")
    item = os.getenv("OP_ITEM", "")
    field = os.getenv("OP_FIELD", "password")
    return asyncio.run(OnePasswordConnector.get_secret(item, field, vault))


def get_llm(temperature: float = 0.0) -> BaseChatModel:
    use_1password = os.getenv("USE_1PASSWORD", "false").lower() == "true"
    if use_1password:
        api_key = _fetch_1password_key()
        os.environ["GEMINI_API_KEY"] = api_key

    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    api_key = os.getenv("GEMINI_API_KEY", "")
    google_creds = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")

    if api_key:
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(api_key=api_key, model=model, temperature=temperature)

    if google_creds:
        from langchain_google_vertexai import ChatVertexAI
        return ChatVertexAI(model=model, temperature=temperature)

    raise RuntimeError(
        "No LLM credentials found. Set GEMINI_API_KEY for Gemini API access, "
        "or set GOOGLE_APPLICATION_CREDENTIALS for Vertex AI access."
    )
