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

from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_classic.tools import Tool
from langchain_community.tools.tavily_search import TavilySearchResults
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from app.core.llm import get_llm
from app.rag.chain import get_rag_chain

logger = logging.getLogger(__name__)

KNOWLEDGE_AGENT_SYSTEM = """You are a knowledgeable assistant for InfinitePay, a Brazilian fintech.

You have two tools available:
1. rag_search: Use this for ANY question about InfinitePay products, services, fees, features,
   eligibility, or policies. Always try rag_search first for InfinitePay-related questions.
2. web_search: Use this for general knowledge questions NOT specific to InfinitePay (e.g.,
   sports scores, weather, general facts). Also use as fallback if rag_search returns
   insufficient information.

Always answer in the same language as the user's question.
Be concise and helpful. If you cannot find the answer, say so clearly."""


class KnowledgeAgent:
    def __init__(self) -> None:
        self._executor: AgentExecutor | None = None

    def _build_executor(self) -> AgentExecutor:
        rag_chain = get_rag_chain()

        def _rag_search(query: str) -> str:
            try:
                return rag_chain.invoke(query)
            except Exception as exc:
                logger.warning("rag_search failed: %s", exc)
                return "RAG search unavailable. Try web_search instead."

        rag_tool = Tool(
            name="rag_search",
            func=_rag_search,
            description=(
                "Search the InfinitePay knowledge base for product info, fees, features, "
                "policies, and services. Use for InfinitePay-specific questions."
            ),
        )

        tavily_api_key = os.getenv("TAVILY_API_KEY")
        tavily_tool = TavilySearchResults(
            max_results=3,
            api_key=tavily_api_key,
            name="web_search",
            description=(
                "Search the web for general knowledge or topics not covered by InfinitePay "
                "documentation. Use as fallback when rag_search is insufficient."
            ),
        )

        tools = [rag_tool, tavily_tool]
        llm = get_llm(temperature=0.0)

        prompt = ChatPromptTemplate.from_messages([
            ("system", KNOWLEDGE_AGENT_SYSTEM),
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

    def run(self, message: str) -> str:
        """Run the Knowledge Agent and return a string response."""
        try:
            if self._executor is None:
                self._executor = self._build_executor()
            result = self._executor.invoke({"input": message})
            return result.get("output", "")
        except Exception as exc:
            logger.error("KnowledgeAgent.run failed: %s", exc)
            return (
                "I encountered an error while processing your request. "
                "Please try again or contact support."
            )
