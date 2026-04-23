import json
import logging
import os
import re

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException

from app.agents.router import RouterAgent
from app.core.auth_middleware import require_auth
from app.schemas.chat import AgentType, ChatRequest, ChatResponse
import app.core.llm as llm_module
from app.core.prompts import CUSTOM_SCOPE_REFUSAL
from app.db.ops_db import log_interaction
from app.agents.ops_intelligence_agent import OperationsIntelligenceAgent

logger = logging.getLogger(__name__)
chat_router = APIRouter()


async def run_ops_intelligence(
    user_id: str,
    agent_label: str,
    message: str,
    response_text: str,
    risk_level,
) -> None:
    """Background task: classify interaction and log to ops.db. Never raises."""
    try:
        classification = OperationsIntelligenceAgent().run(
            user_id=user_id,
            agent_used=agent_label,
            message=message,
            response=response_text,
            risk_level=risk_level,
        )
        log_interaction(
            user_id=user_id,
            agent_used=agent_label,
            interaction_type=classification.interaction_type,
            summary=classification.summary,
            patterns=classification.patterns,
            risk_level=risk_level,
        )
    except Exception as exc:
        logger.warning("run_ops_intelligence failed (non-fatal): %s", exc)


_HUMAN_HANDOFF_READABLE = (
    "Estou conectando você com um especialista agora. / "
    "I'm connecting you with a human support specialist now. "
    "Um membro da nossa equipe estará com você em breve. "
    "Sua solicitação foi registrada."
)


def _dispatch(agent_type: AgentType, message: str, user_id: str, history: list[dict] = []) -> tuple:
    """
    Returns (response_text, agent_label, assessment_or_none).
    assessment is a RiskAssessment object or None if Risk Agent did not run.
    """
    if agent_type == AgentType.KNOWLEDGE:
        from app.agents.knowledge_agent import KnowledgeAgent
        return KnowledgeAgent().run(message, history=history), "KNOWLEDGE", None

    if agent_type == AgentType.CUSTOMER_SUPPORT:
        from app.agents.customer_support_agent import CustomerSupportAgent
        result, assessment = CustomerSupportAgent().run(message, user_id, history=history)
        if isinstance(result, dict) and result.get("type") == "human_handoff":
            logger.info("CustomerSupportAgent escalated to human: %s", result)
            return json.dumps(result), "HUMAN_REDIRECT", assessment
        return result, "CUSTOMER_SUPPORT", assessment

    if agent_type == AgentType.ESCALATION or (
        isinstance(agent_type, str) and agent_type == "HUMAN_REDIRECT"
    ):
        from app.agents.human_redirect_agent import HumanRedirectAgent
        result = HumanRedirectAgent().run(message, user_id)
        logger.info("HumanRedirectAgent payload: %s", result)
        return json.dumps(result), "HUMAN_REDIRECT", None

    # CUSTOM / fallback — deterministic scope refusal, no LLM call
    return CUSTOM_SCOPE_REFUSAL, "CUSTOM", None


@chat_router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, background_tasks: BackgroundTasks, _: str = Depends(require_auth)):
    try:
        if os.getenv("USE_1PASSWORD", "false").lower() == "true":
            llm_module._fetch_1password_key()

        # ── Guardrails check (runs BEFORE router) ─────────────────────────
        from app.guardrails.guardrails import check_guardrails
        guardrail_result = check_guardrails(request.message)
        if guardrail_result.blocked:
            return ChatResponse(
                agent_used="guardrails",
                response="I'm sorry, I can't help with that.",
                metadata={"agent": "guardrails"},
            )
        effective_message = guardrail_result.reframed or request.message
        # ──────────────────────────────────────────────────────────────────

        safe_user_id = re.sub(
            r"['\";\\]|--|\b(DROP|SELECT|INSERT|DELETE|UPDATE|UNION)\b",
            "", request.user_id, flags=re.IGNORECASE,
        ).strip() or "unknown"

        agent_type = RouterAgent().classify(effective_message)
        response_text, agent_label, assessment = _dispatch(agent_type, effective_message, safe_user_id, history=request.history)
        agent_key = agent_label.lower()
        if agent_label != "CUSTOM":
            background_tasks.add_task(
                run_ops_intelligence,
                safe_user_id,
                agent_key,
                effective_message,
                response_text,
                assessment.risk_level if assessment else None,
            )
        if assessment is not None:
            metadata = {
                "agent": agent_key,
                "risk_level": assessment.risk_level,
                "signals": assessment.signals,
                "reasoning": assessment.reasoning,
            }
        else:
            metadata = {"agent": agent_key}
        return ChatResponse(
            agent_used=agent_label,
            response=response_text,
            metadata=metadata,
        )
    except Exception as e:
        logger.error("Chat endpoint error: %s", e)
        raise HTTPException(
            status_code=503,
            detail={"error": "Service temporarily unavailable", "message": str(e)},
        )


@chat_router.get("/users")
async def list_users(_: str = Depends(require_auth)):
    from app.db.mock_db import get_connection
    conn = get_connection()
    rows = conn.execute("SELECT user_id, name FROM accounts ORDER BY user_id").fetchall()
    return [{"user_id": r["user_id"], "name": r["name"]} for r in rows]


@chat_router.get("/health")
async def health():
    return {"status": "ok"}
