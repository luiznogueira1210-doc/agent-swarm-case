import logging
import os

from fastapi import APIRouter, HTTPException

from app.agents.router import RouterAgent
from app.schemas.chat import AgentType, ChatRequest, ChatResponse
import app.core.llm as llm_module

logger = logging.getLogger(__name__)
chat_router = APIRouter()


def _dispatch(agent_type: AgentType, message: str) -> str:
    if agent_type == AgentType.KNOWLEDGE:
        from app.agents.knowledge_agent import KnowledgeAgent
        return KnowledgeAgent().run(message)
    # Stubs for phases 3+
    agent_label = agent_type.value if hasattr(agent_type, "value") else str(agent_type)
    return f"[{agent_label} agent] Full response coming in a later phase."


@chat_router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        if os.getenv("USE_1PASSWORD", "false").lower() == "true":
            llm_module._fetch_1password_key()

        agent_type = RouterAgent().classify(request.message)
        response_text = _dispatch(agent_type, request.message)
        return ChatResponse(
            agent_used=agent_type,
            response=response_text,
            metadata={},
        )
    except Exception as e:
        logger.error("Chat endpoint error: %s", e)
        raise HTTPException(
            status_code=503,
            detail={"error": "Service temporarily unavailable", "message": str(e)},
        )


@chat_router.get("/health")
async def health():
    return {"status": "ok"}
