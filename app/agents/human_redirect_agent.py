"""
app/agents/human_redirect_agent.py
4th custom agent — detects escalation intent and returns a structured handoff payload.
Does NOT invoke the LLM for the handoff itself; the response is deterministic.
"""
import logging

logger = logging.getLogger(__name__)


class HumanRedirectAgent:
    def run(self, message: str, user_id: str, context: str | None = None) -> dict:
        """
        Return a structured human-handoff dict.
        Reason is extracted from keywords in the message; no LLM call is made.
        If context is provided (e.g. a RiskAssessment human_briefing), it is
        included in the payload as 'risk_context'.
        """
        reason = self._extract_reason(message)
        payload = {
            "type": "human_handoff",
            "reason": reason,
            "user_id": user_id,
            "original_message": message,
        }
        if context is not None:
            payload["risk_context"] = context
        logger.info("HumanRedirectAgent: handoff for user=%s reason=%s", user_id, reason)
        return payload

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
