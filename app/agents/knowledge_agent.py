"""
app/agents/knowledge_agent.py — Knowledge Agent with RAG + Tavily web search.

Tools:
    rag_search   — queries Chroma collection (InfinitePay-specific questions)
    web_search   — Tavily (general/off-topic queries)

Usage:
    agent = KnowledgeAgent()
    response: str = agent.run("What are InfinitePay's fees for maquininha?")
    sources: list[str] = agent.last_sources  # populated after run()
"""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache

from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_classic.tools import Tool
from langchain_tavily import TavilySearch
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from app.core.llm import get_llm
from app.core.prompts import CRAG_EVAL_PROMPT, KNOWLEDGE_AGENT_SYSTEM
from app.rag.chain import RAGResult, get_rag_chain

logger = logging.getLogger(__name__)

# Thread-local storage for sources emitted during the most recent rag_search call.
# Using a module-level list is safe because the agent executor runs synchronously.
_last_sources: list[str] = []


def _evaluate_response(question: str, context: str, response: str) -> dict:
    llm = get_llm()
    prompt = CRAG_EVAL_PROMPT.format(question=question, context=context, response=response)
    result = llm.invoke(prompt)
    try:
        return json.loads(result.content)
    except Exception:
        return {"grounded": True, "responsive": True, "reason": "eval failed"}


@lru_cache(maxsize=1)
def _get_executor() -> AgentExecutor:
    rag_chain = get_rag_chain()

    def _rag_search(query: str) -> str:
        global _last_sources
        try:
            result: RAGResult = rag_chain.invoke({"question": query})
            if not result.answer or len(result.answer.strip()) < 10:
                return "NO_RESULTS"
            evaluation = _evaluate_response(query, result.context, result.answer)
            logger.info(
                "CRAG eval: grounded=%s responsive=%s reason=%s",
                evaluation["grounded"], evaluation["responsive"], evaluation["reason"],
            )
            if not evaluation["grounded"] and not evaluation["responsive"]:
                _last_sources = []
                return "NO_RESULTS"
            _last_sources = result.sources
            if not evaluation["grounded"] and evaluation["responsive"]:
                logger.warning(
                    "CRAG: response not fully grounded query=%r reason=%s",
                    query, evaluation["reason"],
                )
                return result.answer + "\n\n*Note: this response may include information beyond the retrieved documents.*"
            return result.answer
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
    def __init__(self) -> None:
        self.last_sources: list[str] = []

    def run(self, message: str, history: list[dict] = []) -> str:
        """Run the Knowledge Agent and return a string response.

        After returning, self.last_sources contains source URLs from the RAG
        retrieval so the API layer can include them in response metadata.
        """
        global _last_sources
        _last_sources = []
        try:
            chat_history = []
            for turn in history:
                if turn.get("role") == "user":
                    chat_history.append(HumanMessage(content=turn["content"]))
                else:
                    chat_history.append(AIMessage(content=turn["content"]))
            result = _get_executor().invoke({"input": message, "chat_history": chat_history})
            self.last_sources = list(_last_sources)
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
