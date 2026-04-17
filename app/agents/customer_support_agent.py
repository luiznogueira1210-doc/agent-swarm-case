"""
app/agents/customer_support_agent.py
LangChain tool-calling agent with two tools backed by the in-memory SQLite mock DB.
Can delegate to HumanRedirectAgent when escalation intent is detected mid-conversation.
"""
from __future__ import annotations

import logging

from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool

from app.core.llm import get_llm
from app.core.prompts import CUSTOMER_SUPPORT_SYSTEM_PROMPT
from app.db.mock_db import get_connection

logger = logging.getLogger(__name__)

# ── Escalation-intent keywords (used before LLM call to short-circuit) ────────
_ESCALATION_KEYWORDS = [
    "falar com humano", "falar com atendente", "speak to human", "talk to human",
    "talk to a human", "speak to a human", "want a human", "need a human",
    "want to speak", "want to talk", "angry", "furious", "terrible", "worst",
    "complaint", "sue", "lawyer",
]


@tool
def get_account_status(user_id: str) -> dict:
    """
    Look up the account status for a given user_id.
    Returns account info dict or {'error': 'user not found'} for unknown IDs.
    """
    conn = get_connection()
    row = conn.execute(
        "SELECT user_id, name, plan, status, balance FROM accounts WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if row is None:
        return {"error": "user not found"}
    return dict(row)


@tool
def get_transaction_history(user_id: str, limit: int = 5) -> list:
    """
    Return the most recent transactions for a given user_id.
    Returns a list of transaction dicts (up to `limit` items).
    """
    conn = get_connection()
    rows = conn.execute(
        """SELECT id, user_id, amount, type, description, date
           FROM transactions
           WHERE user_id = ?
           ORDER BY id DESC
           LIMIT ?""",
        (user_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


class CustomerSupportAgent:
    def run(self, message: str, user_id: str) -> dict | str:
        """
        Run the agent. Returns a string response normally, or a handoff dict if
        escalation intent is detected (either by keyword or in LLM output).
        """
        # Fast-path: keyword-based escalation check before LLM call
        msg_lower = message.lower()
        if any(kw in msg_lower for kw in _ESCALATION_KEYWORDS):
            from app.agents.human_redirect_agent import HumanRedirectAgent
            return HumanRedirectAgent().run(message, user_id), None

        try:
            llm = get_llm(temperature=0.0)
            prompt = ChatPromptTemplate.from_messages([
                ("system", CUSTOMER_SUPPORT_SYSTEM_PROMPT),
                ("human", "user_id: {user_id}\n\n{input}"),
                ("placeholder", "{agent_scratchpad}"),
            ])
            agent = create_tool_calling_agent(llm, [get_account_status, get_transaction_history], prompt)
            executor = AgentExecutor(agent=agent, tools=[get_account_status, get_transaction_history], verbose=False)
            result = executor.invoke({"input": message, "user_id": user_id})
            output = result.get("output", "")

            # Post-LLM escalation check
            if "ESCALATE" in output.upper():
                from app.agents.human_redirect_agent import HumanRedirectAgent
                return HumanRedirectAgent().run(message, user_id), None

            # Post-executor risk evaluation — always run after every AgentExecutor run
            account_data = get_account_status.func(user_id)
            transaction_data = get_transaction_history.func(user_id, limit=5)
            from app.agents.risk_agent import RiskAgent
            assessment = RiskAgent().run(user_id, account_data, transaction_data, message)
            if assessment.risk_level == "HIGH":
                from app.agents.human_redirect_agent import HumanRedirectAgent
                return HumanRedirectAgent().run(message, user_id, context=assessment.human_briefing), assessment

            return output, assessment
        except Exception as exc:
            logger.error("CustomerSupportAgent error: %s", exc)
            return "Sorry, I encountered an error processing your request: {}".format(exc), None
