"""
app/agents/human_redirect_agent.py
4th custom agent — detects escalation intent and returns a structured handoff payload.
Does NOT invoke the LLM for the handoff itself; the response is deterministic.
"""
import logging

logger = logging.getLogger(__name__)


class HumanRedirectAgent:
    def run(self, message: str, user_id: str, context: str | None = None) -> str:
        """
        Return a human-readable escalation message.
        Reason is extracted from keywords in the message; no LLM call is made.
        """
        reason = self._extract_reason(message)
        logger.info("HumanRedirectAgent: handoff for user=%s reason=%s", user_id, reason)
        return (
            "Estou conectando você com um especialista agora. / "
            "I'm connecting you with a human support specialist now. "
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
