from enum import Enum
from pydantic import BaseModel, ConfigDict


class AgentType(str, Enum):
    KNOWLEDGE = "KNOWLEDGE"
    CUSTOMER_SUPPORT = "CUSTOMER_SUPPORT"
    CUSTOM = "CUSTOM"
    ESCALATION = "ESCALATION"


class ChatRequest(BaseModel):
    message: str
    user_id: str
    history: list[dict] = []


class ChatResponse(BaseModel):
    model_config = ConfigDict(use_enum_values=True)
    agent_used: str
    response: str
    metadata: dict = {}
