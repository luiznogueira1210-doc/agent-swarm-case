"""
app/agents/customer_support_agent.py
Fetches account/transaction data deterministically then asks the LLM to respond.
No tool-calling agent — data is injected directly into the prompt context.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, Future

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_llm
from app.core.prompts import CUSTOMER_SUPPORT_SYSTEM_PROMPT
from app.db.mock_db import get_connection

logger = logging.getLogger(__name__)

_ESCALATION_KEYWORDS = [
    "falar com humano", "falar com atendente", "speak to human", "talk to human",
    "talk to a human", "speak to a human", "want a human", "need a human",
    "want to speak", "want to talk", "angry", "furious", "terrible", "worst",
    "complaint", "sue", "lawyer",
]


def _get_account_status(user_id: str) -> dict:
    conn = get_connection()
    row = conn.execute(
        "SELECT user_id, name, plan, status, balance FROM accounts WHERE user_id = ?",
        (user_id.strip(),),
    ).fetchone()
    if row is None:
        return f"Account not found for user_id: {user_id}"
    return dict(row)


def _get_transaction_history(user_id: str) -> list:
    conn = get_connection()
    rows = conn.execute(
        """SELECT id, user_id, amount, type, description, date
           FROM transactions
           WHERE user_id = ?
           ORDER BY id DESC
           LIMIT 5""",
        (user_id.strip(),),
    ).fetchall()
    return [dict(r) for r in rows]


class CustomerSupportAgent:
    def run(self, message: str, user_id: str) -> tuple:
        """
        Returns (response_text, assessment_or_none).
        Fetches account and transaction data upfront and injects into prompt —
        no tool-calling, fully compatible with Groq and Gemini.
        """
        msg_lower = message.lower()
        if any(kw in msg_lower for kw in _ESCALATION_KEYWORDS):
            from app.agents.human_redirect_agent import HumanRedirectAgent
            return HumanRedirectAgent().run(message, user_id), None

        safe_user_id = re.sub(r"['\";\\]|--|\bDROP\b|\bSELECT\b", "", user_id, flags=re.IGNORECASE).strip()

        try:
            account_data = _get_account_status(safe_user_id)
            transaction_data = _get_transaction_history(safe_user_id)

            human_content = (
                f"user_id: {user_id}\n"
                f"Account data: {account_data}\n"
                f"Recent transactions: {transaction_data}\n\n"
                f"User message: {message}"
            )

            llm = get_llm(temperature=0.0)

            from app.agents.risk_agent import RiskAgent

            with ThreadPoolExecutor(max_workers=2) as pool:
                llm_future: Future = pool.submit(
                    llm.invoke,
                    [SystemMessage(content=CUSTOMER_SUPPORT_SYSTEM_PROMPT),
                     HumanMessage(content=human_content)],
                )
                risk_future: Future = pool.submit(
                    RiskAgent().run, user_id, account_data, transaction_data, message
                )
                response = llm_future.result()
                assessment = risk_future.result()

            output = response.content
            if isinstance(output, list):
                output = "".join(
                    item.get("text", "") if isinstance(item, dict) else str(item)
                    for item in output
                )

            if "ESCALATE" in output.upper():
                from app.agents.human_redirect_agent import HumanRedirectAgent
                return HumanRedirectAgent().run(message, user_id), None

            if assessment.risk_level == "HIGH":
                from app.agents.human_redirect_agent import HumanRedirectAgent
                return HumanRedirectAgent().run(message, user_id, context=assessment.human_briefing), assessment

            return output, assessment
        except Exception as exc:
            logger.error("CustomerSupportAgent error: %s", exc)
            return "Sorry, I encountered an error processing your request: {}".format(exc), None
