"""
app/agents/knowledge_agent.py — Knowledge Agent with RAG + Tavily web search.

Tools:
    rag_search   — queries Chroma collection (InfinitePay-specific questions)
    web_search   — Tavily (general/off-topic queries)

Usage:
    agent = KnowledgeAgent()
    response: str = agent.run("What are InfinitePay's fees for maquininha?")
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache

from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_classic.tools import Tool
from langchain_tavily import TavilySearch
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from app.core.llm import get_llm
from app.core.prompts import KNOWLEDGE_AGENT_SYSTEM
from app.rag.chain import get_rag_chain

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_executor() -> AgentExecutor:
    rag_chain = get_rag_chain()

    def _rag_search(query: str) -> str:
        try:
            result = rag_chain.invoke(query)
            if not result or len(result.strip()) < 10:
                return "NO_RESULTS"
            return result
        except Exception as exc:
            logger.warning("rag_search failed query=%r error=%s", query, repr(exc))
            return "NO_RESULTS"

    rag_tool = Tool(
        name="rag_search",
        func=_rag_search,
        description=(
            "Search the InfinitePay knowledge base for product info, fees, features, "
            "policies, and services. Use for InfinitePay-specific questions."
        ),
    )

    tavily_api_key = os.getenv("TAVILY_API_KEY")
    _tavily = TavilySearch(max_results=3, api_key=tavily_api_key)

    def _web_search(query: str) -> str:
        try:
            return _tavily.invoke(query)
        except Exception as exc:
            logger.warning("web_search failed: %s", exc)
            return "Web search unavailable."

    web_tool = Tool(
        name="web_search",
        func=_web_search,
        description=(
            "Search the web for general knowledge or topics not covered by InfinitePay "
            "documentation. Use as fallback when rag_search is insufficient."
        ),
    )

    tools = [rag_tool, web_tool]
    llm = get_llm(temperature=0.1)

    prompt = ChatPromptTemplate.from_messages([
        ("system", KNOWLEDGE_AGENT_SYSTEM),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "{input}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    agent = create_tool_calling_agent(llm=llm, tools=tools, prompt=prompt)
    return AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=False,
        handle_parsing_errors=True,
        max_iterations=5,
    )


class KnowledgeAgent:
    def run(self, message: str, history: list[dict] = []) -> str:
        """Run the Knowledge Agent and return a string response."""
        try:
            chat_history = []
            for turn in history:
                if turn.get("role") == "user":
                    chat_history.append(HumanMessage(content=turn["content"]))
                else:
                    chat_history.append(AIMessage(content=turn["content"]))
            result = _get_executor().invoke({"input": message, "chat_history": chat_history})
            output = result.get("output", "")
            if isinstance(output, list):
                parts = []
                for item in output:
                    if isinstance(item, dict):
                        parts.append(item.get("text", ""))
                    else:
                        parts.append(str(item))
                output = "".join(parts)
            return output
        except Exception as exc:
            logger.error("KnowledgeAgent.run failed: %s", exc)
            return "Não consegui processar sua solicitação no momento. Por favor, tente novamente."
