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


_executor_instance: AgentExecutor | None = None


def _get_executor() -> AgentExecutor:
    global _executor_instance
    if _executor_instance is None:
        _executor_instance = _build_executor()
    return _executor_instance


def _invalidate_executor() -> None:
    global _executor_instance
    _executor_instance = None


def _build_executor() -> AgentExecutor:
    rag_chain = get_rag_chain()

    def _rag_search(query: str) -> str:
        global _last_sources
        try:
            result: RAGResult = rag_chain.invoke({"question": query})
            _refusal_phrases = ("não encontrei", "não tenho informação", "não sei", "i don't have")
            if (
                not result.answer
                or not result.answer.strip()
                or len(result.answer.strip()) < 10
                or any(p in result.answer.lower() for p in _refusal_phrases)
            ):
                logger.warning("RAG returned empty/refusal for query=%r — falling back", query)
                return "NO_RESULTS"
            evaluation = _evaluate_response(query, result.context, result.answer)
            logger.info(
                "CRAG eval: grounded=%s responsive=%s reason=%s",
                evaluation["grounded"], evaluation["responsive"], evaluation["reason"],
            )
            if not evaluation["grounded"] and not evaluation["responsive"]:
                _last_sources = []
                logger.warning("RAG returned empty/refusal for query=%r — falling back", query)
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
    _tavily_focused = TavilySearch(
        max_results=5,
        include_domains=["infinitepay.io", "blog.infinitepay.io"],
        search_depth="advanced",
        api_key=tavily_api_key,
    )
    _tavily_broad = TavilySearch(
        max_results=5,
        search_depth="advanced",
        api_key=tavily_api_key,
    )

    def _web_search_focused(query: str) -> str:
        """Use this tool when rag_search returns NO_RESULTS.
        First call: include 'InfinitePay' in the query and set
        include_domains=['infinitepay.io', 'blog.infinitepay.io'].
        Second call (if first returns nothing useful): broaden the search
        to include third-party sources mentioning InfinitePay — remove
        domain restriction, add 'InfinitePay' to the query string.
        Always try twice before concluding no information is available."""
        try:
            return _tavily_focused.invoke(query)
        except Exception as exc:
            logger.warning("web_search_focused failed: %s", exc)
            return "Web search unavailable."

    def _web_search_broad(query: str) -> str:
        """Use this tool when web_search_focused returns nothing useful.
        Searches across all domains for third-party sources mentioning InfinitePay
        (reviews, comparisons, news coverage). Always include 'InfinitePay' in the
        query string. This is the last search step before giving the fallback response."""
        try:
            return _tavily_broad.invoke(query)
        except Exception as exc:
            logger.warning("web_search_broad failed: %s", exc)
            return "Web search unavailable."

    web_tool_focused = Tool(
        name="web_search_focused",
        func=_web_search_focused,
        description=(
            "Use this tool when rag_search returns NO_RESULTS or low confidence. "
            "Searches only infinitepay.io and blog.infinitepay.io. "
            "Always include 'InfinitePay' or 'site:infinitepay.io' in the query. "
            "If this returns nothing useful, call web_search_broad next."
        ),
    )

    web_tool_broad = Tool(
        name="web_search_broad",
        func=_web_search_broad,
        description=(
            "Use this tool only after web_search_focused returns nothing useful. "
            "Searches all domains for third-party sources that mention InfinitePay "
            "(reviews, comparisons, news). Always include 'InfinitePay' in the query string. "
            "This is the final search step before giving the last-resort response."
        ),
    )

    tools = [rag_tool, web_tool_focused, web_tool_broad]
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
        max_iterations=8,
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
            output = output.strip()
            if not output:
                return (
                    "Olá! Para começar a vender com a InfinitePay, você precisa "
                    "baixar o aplicativo e criar sua conta gratuitamente. "
                    "Com o plano Starter você já aceita Pix, débito e crédito "
                    "sem mensalidade. Posso te explicar mais sobre algum produto "
                    "específico ou como funciona o processo de cadastro?"
                )
            return output
        except Exception as exc:
            logger.error("KnowledgeAgent.run failed: %s", exc)
            return "Não consegui processar sua solicitação no momento. Por favor, tente novamente."
