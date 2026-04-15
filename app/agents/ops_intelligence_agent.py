"""
app/agents/ops_intelligence_agent.py
LLM-backed interaction classifier. Receives full interaction context and returns
a structured OpsClassification used to log operational data to ops_db.
"""
from __future__ import annotations

import logging

from pydantic import BaseModel

from app.core.llm import get_llm
from app.core.prompts import OPS_INTELLIGENCE_SYSTEM_PROMPT

logger = logging.getLogger(__name__)


class OpsClassification(BaseModel):
    interaction_type: str
    summary: str
    patterns: list


class OperationsIntelligenceAgent:
    def run(
        self,
        *,
        user_id: str,
        agent_used: str,
        message: str,
        response: str,
        risk_level=None,
    ) -> OpsClassification:
        """
        Classify the completed interaction and return structured ops data.
        Never raises — caller must handle exceptions.
        """
        llm = get_llm(temperature=0.0)
        structured_llm = llm.with_structured_output(OpsClassification)

        risk_info = f"Risk Level: {risk_level}" if risk_level else "Risk Level: N/A (Risk Agent did not run)"

        human_content = (
            f"User ID: {user_id}\n"
            f"Agent Used: {agent_used}\n"
            f"User Message: {message}\n"
            f"Agent Response: {response}\n"
            f"{risk_info}"
        )

        from langchain_core.messages import HumanMessage, SystemMessage
        messages = [
            SystemMessage(content=OPS_INTELLIGENCE_SYSTEM_PROMPT),
            HumanMessage(content=human_content),
        ]

        classification: OpsClassification = structured_llm.invoke(messages)
        logger.info(
            "OperationsIntelligenceAgent: user=%s agent=%s type=%s",
            user_id,
            agent_used,
            classification.interaction_type,
        )
        return classification
