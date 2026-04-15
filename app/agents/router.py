from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_llm
from app.core.prompts import ROUTER_SYSTEM_PROMPT
from app.schemas.chat import AgentType

_RAW_TO_AGENT_TYPE = {
    "KNOWLEDGE": AgentType.KNOWLEDGE,
    "CUSTOMER_SUPPORT": AgentType.CUSTOMER_SUPPORT,
    "HUMAN_REDIRECT": AgentType.ESCALATION,
    "CUSTOM": AgentType.CUSTOM,
    "GENERAL": AgentType.CUSTOM,
    "ESCALATION": AgentType.ESCALATION,
}


class RouterAgent:
    def classify(self, message: str) -> AgentType:
        try:
            llm = get_llm(temperature=0.0)
            messages = [SystemMessage(content=ROUTER_SYSTEM_PROMPT), HumanMessage(content=message)]
            response = llm.invoke(messages)
            raw = response.content.strip().upper()
            return _RAW_TO_AGENT_TYPE.get(raw, AgentType.ESCALATION)
        except Exception:
            return AgentType.ESCALATION
