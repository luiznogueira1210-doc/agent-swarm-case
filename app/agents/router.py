from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_llm
from app.schemas.chat import AgentType

SYSTEM_PROMPT = """You are a message router for InfinitePay's customer support system.
Classify the user message into exactly one category.
Return ONLY the category name, nothing else.

Categories:
- KNOWLEDGE: questions about InfinitePay products, pricing, features, policies, how-to guides
- CUSTOMER_SUPPORT: account issues, checking account status, transaction history, billing, technical problems with the account
- HUMAN_REDIRECT: explicit requests to speak with a human agent, strong frustration signals, formal complaints
- CUSTOM: anything else (off-topic questions, general knowledge, unrelated topics)"""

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
            messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=message)]
            response = llm.invoke(messages)
            raw = response.content.strip().upper()
            return _RAW_TO_AGENT_TYPE.get(raw, AgentType.ESCALATION)
        except Exception:
            return AgentType.ESCALATION
