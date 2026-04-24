"""
app/agents/human_redirect_agent.py
4th custom agent — detects escalation intent and returns a human-readable handoff message.
Does NOT invoke the LLM for the handoff itself; the response is deterministic.
"""
import json
import logging

logger = logging.getLogger(__name__)


class HumanRedirectAgent:
    def run(self, message: str, user_id: str, context: str | None = None) -> str:
        """
        Log a structured handoff payload and return a human-readable Portuguese message.
        Reason is extracted from keywords in the message; no LLM call is made.
        """
        reason = self._extract_reason(message)
        payload: dict = {
            "type": "human_handoff",
            "user_id": user_id,
            "reason": reason,
            "original_message": message,
        }
        if context is not None:
            payload["risk_context"] = context
        logger.info("Human handoff: %s", json.dumps(payload))
        return (
            "Estou conectando você com um especialista agora. "
            "Um membro da nossa equipe estará com você em breve. "
            "Sua solicitação foi registrada."
        )

    def _extract_reason(self, message: str) -> str:
        msg_lower = message.lower()
        if any(w in msg_lower for w in ("falar com humano", "falar com atendente", "speak to human",
                                         "talk to human", "talk to a human", "speak to a human",
                                         "want a human", "need a human")):
            return "User explicitly requested human agent"
        if any(w in msg_lower for w in ("angry", "furious", "terrible", "worst", "outraged",
                                         "frustrado", "péssimo", "horrível")):
            return "User expressed strong frustration"
        if any(w in msg_lower for w in ("complaint", "sue", "lawyer", "reclamação", "processo")):
            return "User indicated intent to escalate formally"
        return "Escalation intent detected"
