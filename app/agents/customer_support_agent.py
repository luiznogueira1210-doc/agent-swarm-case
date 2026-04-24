"""
app/agents/customer_support_agent.py
Fetches account/transaction data deterministically then asks the LLM to respond.
No tool-calling agent — data is injected directly into the prompt context.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, Future

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool

from app.core.llm import get_llm
from app.core.prompts import CUSTOMER_SUPPORT_SYSTEM_PROMPT
from app.db.mock_db import get_connection

logger = logging.getLogger(__name__)

_INTERNAL_AGENT_NAMES = re.compile(
    r"\b(KnowledgeAgent|RiskAgent|HumanRedirectAgent|OperationsIntelligenceAgent|RouterAgent|CustomerSupportAgent)\b",
    re.IGNORECASE,
)


def _sanitize_response(text: str) -> str:
    return _INTERNAL_AGENT_NAMES.sub("our support system", text)


_ESCALATION_KEYWORDS = [
    "falar com humano", "falar com atendente", "speak to human", "talk to human",
    "talk to a human", "speak to a human", "want a human", "need a human",
    "want to speak", "want to talk", "angry", "furious", "terrible", "worst",
    "complaint", "sue", "lawyer",
]

_ACCOUNT_STATUS_PATTERNS = [
    "account status", "what is my", "my status", "estado da conta",
    "status da conta", "minha conta", "bloqueio", "qual.*status",
    "qual.*conta", "como.*conta", "what is my account", "existe algum bloqueio",
]

_USER_ESCALATION_KEYWORDS = [
    "humano", "pessoa", "atendente", "manager",
    "human", "cancel", "cancelar", "absurdo",
    "ridiculous", "furious", "terrível", "worst",
    "waiting for hours", "esperando",
]

@tool
def get_account_status(user_id: str) -> dict:
    """
    Use this tool ALWAYS as the first step for any customer support interaction.
    Returns: plan name, account status (active/suspended/under_review),
    current balance, monthly_revenue_brl (the declared monthly revenue that
    determines the user's plan tier — use this when the user asks about
    faturamento, receita, or revenue), and suspension_reason (use this when
    the user asks why their account is blocked or suspended).
    Never calculate revenue from transaction history. Always use monthly_revenue_brl
    from this tool.
    """
    conn = get_connection()
    row = conn.execute(
        "SELECT user_id, name, plan, status, balance, monthly_revenue_brl, suspension_reason "
        "FROM accounts WHERE user_id = ?",
        (user_id.strip(),),
    ).fetchone()
    if row is None:
        return {"error": "user not found"}
    return dict(row)


@tool
def get_transaction_history(user_id: str, limit: int = 6) -> list:
    """
    Use this tool when the user asks about: recent transactions, spending, sales,
    what happened in their account, specific charges, estornos, or anything
    involving movement of money. Also use when the user disputes a charge or
    asks 'quanto gastei' or 'minhas vendas recentes'.
    Returns: up to 6 recent transactions with date, amount, type
    (pix/debit/credit_1x/credit_12x), and merchant description.
    """
    conn = get_connection()
    rows = conn.execute(
        """SELECT id, user_id, amount, type, description, date
           FROM transactions
           WHERE user_id = ?
           ORDER BY id DESC
           LIMIT ?""",
        (user_id.strip(), limit),
    ).fetchall()
    return [dict(r) for r in rows]


@tool
def get_plan_rates(plan: str) -> dict:
    """
    Use this tool whenever the user asks about: their rates (taxas), fees,
    plan conditions, what they pay per transaction, or comparisons between plans.
    Also use proactively after get_account_status when the user's question
    is about costs — don't wait for them to ask explicitly about rates.
    Returns: pix_rate, debit_rate, credit_1x_rate, credit_12x_rate,
    monthly_fee, and revenue_threshold for the user's current plan.
    Input: the plan name returned by get_account_status (e.g. "pro", "basic").
    """
    conn = get_connection()
    row = conn.execute(
        "SELECT plan, pix_rate, debit_rate, credit_1x_rate, credit_12x_rate, "
        "monthly_fee_brl, revenue_threshold_brl FROM plan_rates WHERE plan = ?",
        (plan.strip(),),
    ).fetchone()
    if row is None:
        return {"error": "plan not found"}
    return dict(row)


@tool
def get_plan_upgrade_info(current_plan: str) -> dict:
    """
    Use this tool when the user asks about: upgrading their plan, conditions
    to enter a higher plan, differences between plans, or whether they qualify
    for a better rate. Also use when the upsell opportunity is clear —
    user's monthly_revenue_brl is close to or above the next tier threshold.
    Returns: full comparison of all plan tiers (rates + revenue thresholds)
    and which tier the user currently qualifies for based on their revenue.
    Input: the user's current plan name.
    """
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM plan_rates ORDER BY revenue_threshold_brl ASC"
    ).fetchall()

    plans = []
    for row in rows:
        plans.append({
            "plan": row[0],
            "pix_rate": row[1],
            "debit_rate": row[2],
            "credit_1x_rate": row[3],
            "credit_12x_rate": row[4],
            "monthly_fee": row[5],
            "min_monthly_revenue_brl": row[6],
        })

    return {
        "all_plans": plans,
        "current_plan": current_plan,
        "note": "Plans are tiered by declared monthly revenue. Higher revenue = lower rates. No monthly fee on any plan.",
    }


tools = [get_account_status, get_transaction_history, get_plan_rates, get_plan_upgrade_info]


def _extract_output(response) -> str:
    output = response.content
    if isinstance(output, list):
        output = "".join(
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in output
        )
    return output


class CustomerSupportAgent:
    def run(self, message: str, user_id: str, history: list[dict] = []) -> tuple:
        """
        Returns (response_text, assessment_or_none).
        Fetches account and transaction data upfront and injects into prompt —
        no tool-calling, fully compatible with Groq and Gemini.
        """
        msg_lower = message.lower()
        if any(kw in msg_lower for kw in _ESCALATION_KEYWORDS):
            from app.agents.human_redirect_agent import HumanRedirectAgent
            payload = HumanRedirectAgent().run(message, user_id)
            logger.info("CustomerSupportAgent early escalation: %s", payload)
            return payload, None

        safe_user_id = re.sub(r"['\";\\]|--|\bDROP\b|\bSELECT\b", "", user_id, flags=re.IGNORECASE).strip()

        try:
            account_data = get_account_status.invoke({"user_id": safe_user_id})
            transaction_data = get_transaction_history.invoke({"user_id": safe_user_id, "limit": 6})

            human_content = (
                f"user_id: {user_id}\n"
                f"Account data: {account_data}\n"
                f"Recent transactions: {transaction_data}\n\n"
                f"User message: {message}"
            )

            llm = get_llm(temperature=0.0)

            chat_history = []
            for turn in history:
                if turn.get("role") == "user":
                    chat_history.append(HumanMessage(content=turn["content"]))
                else:
                    chat_history.append(AIMessage(content=turn["content"]))

            from app.agents.risk_agent import RiskAgent

            with ThreadPoolExecutor(max_workers=2) as pool:
                llm_future: Future = pool.submit(
                    llm.invoke,
                    [SystemMessage(content=CUSTOMER_SUPPORT_SYSTEM_PROMPT),
                     *chat_history,
                     HumanMessage(content=human_content)],
                )
                risk_future: Future = pool.submit(
                    RiskAgent().run, user_id, account_data, transaction_data, message
                )
                response = llm_future.result()
                assessment = risk_future.result()

            output = _sanitize_response(_extract_output(response))

            is_status_query = any(
                re.search(p, msg_lower) for p in _ACCOUNT_STATUS_PATTERNS
            )
            user_wants_escalation = any(kw in msg_lower for kw in _USER_ESCALATION_KEYWORDS)

            escalating = "ESCALATE" in output.upper() or output.startswith("Estou conectando")

            if escalating and not user_wants_escalation:
                reinvoke = llm.invoke([
                    SystemMessage(content=CUSTOMER_SUPPORT_SYSTEM_PROMPT),
                    *chat_history,
                    HumanMessage(content=(
                        "DO NOT ESCALATE. Report account data factually only.\n"
                        + human_content
                    )),
                ])
                output = _sanitize_response(_extract_output(reinvoke))
            elif escalating and not is_status_query:
                from app.agents.human_redirect_agent import HumanRedirectAgent
                payload = HumanRedirectAgent().run(message, user_id)
                logger.info("CustomerSupportAgent LLM-triggered escalation: %s", payload)
                return payload, None

            if assessment.risk_level == "HIGH":
                _INFORMATIONAL_PATTERNS = re.compile(
                    r'\b(saldo|extrato|transaç|taxa|rate|balance|statement)\b',
                    re.IGNORECASE,
                )
                if _INFORMATIONAL_PATTERNS.search(message):
                    output += "\n\nObs: sua conta está com restrições no momento. Para mais detalhes, nossa equipe entrará em contato."
                else:
                    from app.agents.human_redirect_agent import HumanRedirectAgent
                    payload = HumanRedirectAgent().run(message, user_id, context=assessment.human_briefing)
                    logger.info("CustomerSupportAgent HIGH risk escalation: %s", payload)
                    return payload, assessment

            return output, assessment
        except Exception as exc:
            logger.error("CustomerSupportAgent error: %s", exc)
            return "Sorry, I encountered an error processing your request: {}".format(exc), None
