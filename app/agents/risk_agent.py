"""
app/agents/risk_agent.py
LLM-backed fraud/risk evaluator. Accepts account and transaction data and
emits a structured RiskAssessment used to route the response in CustomerSupportAgent.
"""
from __future__ import annotations

import logging
from typing import Literal

from pydantic import BaseModel

from app.core.llm import get_llm
from app.core.prompts import RISK_AGENT_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class RiskAssessment(BaseModel):
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    signals: list[str]
    reasoning: str
    recommended_action: str
    human_briefing: str


class RiskAgent:
    def run(
        self,
        user_id: str,
        account_data: dict,
        transaction_data: list,
        original_message: str,
    ) -> RiskAssessment:
        """
        Evaluate fraud/risk signals for a user.

        Returns a RiskAssessment with risk_level LOW/MEDIUM/HIGH.
        """
        llm = get_llm(temperature=0.0)
        structured_llm = llm.with_structured_output(RiskAssessment)

        human_content = (
            f"User ID: {user_id}\n"
            f"Account Data: {account_data}\n"
            f"Transaction History: {transaction_data}\n"
            f"Original Message: {original_message}"
        )

        from langchain_core.messages import HumanMessage, SystemMessage
        messages = [
            SystemMessage(content=RISK_AGENT_SYSTEM_PROMPT),
            HumanMessage(content=human_content),
        ]

        assessment: RiskAssessment = structured_llm.invoke(messages)
        logger.info(
            "RiskAgent: user=%s risk_level=%s signals=%s",
            user_id,
            assessment.risk_level,
            assessment.signals,
        )
        return assessment
