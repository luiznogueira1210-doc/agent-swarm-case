import re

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

# Rule-based fast-path: (compiled pattern, AgentType)
# Checked in order; first match wins. Falls back to LLM when none fire.
_RULES: list[tuple[re.Pattern, AgentType]] = [
    (
        re.compile(
            r"\b(falar com humano|falar com atendente|speak to human|talk to human|"
            r"want a human|need a human|want to speak|want to talk|atendente humano)\b",
            re.IGNORECASE,
        ),
        AgentType.ESCALATION,
    ),
    (
        re.compile(
            r"\b(roubado|roubaram|bloquear\s+conta|trocar\s+senha|recuperar\s+acesso|"
            r"celular\s+roubado|perdi\s+o\s+celular|como\s+bloquear|como\s+trocar)\b",
            re.IGNORECASE,
        ),
        AgentType.KNOWLEDGE,
    ),
    (
        re.compile(
            r"\b(minha conta|meu saldo|saldo|extrato|minha fatura|meu plano|"
            r"minhas transa[çc][oõ]es?|transfer[eê]ncia|cobran[çc]a|"
            r"my account|my balance|my transactions?|transaction history)\b",
            re.IGNORECASE,
        ),
        AgentType.CUSTOMER_SUPPORT,
    ),
    (
        re.compile(
            r"\b(taxa|tarifa|maquininha|produto|como funciona|o que [eé]|"
            r"fee|fees|rate|rates|how does|what is|what are|"
            r"infinitepay|infinitepay)\b",
            re.IGNORECASE,
        ),
        AgentType.KNOWLEDGE,
    ),
    (
        re.compile(
            r"\b(jogo|partida|futebol|placar|gol|campeonato|time|clube|"
            r"palmeiras|flamengo|corinthians|nba|nfl|soccer|football|match|"
            r"score|league)\b",
            re.IGNORECASE,
        ),
        AgentType.CUSTOM,
    ),
    (
        re.compile(
            r"\b(not[ií]cias|news|manchete|jornal)\b",
            re.IGNORECASE,
        ),
        AgentType.CUSTOM,
    ),
    (
        re.compile(
            r"\b(filme|s[eé]rie|m[uú]sica|celebridade)\b",
            re.IGNORECASE,
        ),
        AgentType.CUSTOM,
    ),
]


class RouterAgent:
    def classify(self, message: str) -> AgentType:
        # Fast path: rule-based classification (no LLM call)
        for pattern, agent_type in _RULES:
            if pattern.search(message):
                return agent_type

        # Fallback: LLM classification for ambiguous messages
        try:
            llm = get_llm(temperature=0.0)
            messages = [SystemMessage(content=ROUTER_SYSTEM_PROMPT), HumanMessage(content=message)]
            response = llm.invoke(messages)
            raw = response.content.strip().upper()
            return _RAW_TO_AGENT_TYPE.get(raw, AgentType.ESCALATION)
        except Exception:
            return AgentType.ESCALATION
