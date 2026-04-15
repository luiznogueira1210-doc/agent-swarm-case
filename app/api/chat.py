import json
import logging
import os

from fastapi import APIRouter, HTTPException

from app.agents.router import RouterAgent
from app.schemas.chat import AgentType, ChatRequest, ChatResponse
import app.core.llm as llm_module

logger = logging.getLogger(__name__)
chat_router = APIRouter()


def _dispatch(agent_type: AgentType, message: str, user_id: str) -> tuple:
    """
    Returns (response_text, agent_label).
    agent_label is used in the ChatResponse.metadata["agent"] field.
    """
    if agent_type == AgentType.KNOWLEDGE:
        from app.agents.knowledge_agent import KnowledgeAgent
        return KnowledgeAgent().run(message), "knowledge"

    if agent_type == AgentType.CUSTOMER_SUPPORT:
        from app.agents.customer_support_agent import CustomerSupportAgent
        result = CustomerSupportAgent().run(message, user_id)
        if isinstance(result, dict):
            # Escalated to human redirect inside CustomerSupportAgent
            return json.dumps(result), "human_redirect"
        return result, "customer_support"

    if agent_type == AgentType.ESCALATION:
        from app.agents.human_redirect_agent import HumanRedirectAgent
        result = HumanRedirectAgent().run(message, user_id)
        return json.dumps(result), "human_redirect"

    # CUSTOM / fallback
    agent_label = agent_type.value if hasattr(agent_type, "value") else str(agent_type)
    return "[{} agent] I'm here to help with InfinitePay questions.".format(agent_label), "custom"


@chat_router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    try:
        if os.getenv("USE_1PASSWORD", "false").lower() == "true":
            llm_module._fetch_1password_key()

        # ── Guardrails check (runs BEFORE router) ─────────────────────────
        from app.guardrails.guardrails import check_guardrails
        guardrail_result = check_guardrails(request.message)
        if guardrail_result.blocked:
            return ChatResponse(
                agent_used=AgentType.CUSTOM,
                response="I'm sorry, I can't help with that.",
                metadata={"agent": "guardrails"},
            )
        effective_message = guardrail_result.reframed or request.message
        # ──────────────────────────────────────────────────────────────────

        agent_type = RouterAgent().classify(effective_message)
        response_text, agent_label = _dispatch(agent_type, effective_message, request.user_id)
        return ChatResponse(
            agent_used=agent_type,
            response=response_text,
            metadata={"agent": agent_label},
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
