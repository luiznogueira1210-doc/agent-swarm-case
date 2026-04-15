from langchain_core.messages import HumanMessage, SystemMessage

from app.core.llm import get_llm
from app.schemas.chat import AgentType

SYSTEM_PROMPT = """You are a message router. Classify the user message into exactly one category.
Return ONLY the category name, nothing else.

Categories:
- KNOWLEDGE: questions about InfinitePay products, pricing, features, policies
- CUSTOMER_SUPPORT: account issues, transactions, billing, technical support requests
- ESCALATION: requests to speak with a human, frustration signals, or ambiguous intent
- CUSTOM: anything else (off-topic questions, general knowledge)"""


class RouterAgent:
    def classify(self, message: str) -> AgentType:
        try:
            llm = get_llm(temperature=0.0)
            messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=message)]
            response = llm.invoke(messages)
            raw = response.content.strip().upper()
            return AgentType(raw)
        except Exception:
            return AgentType.ESCALATION
