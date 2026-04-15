"""
app/rag/chain.py — LCEL retrieval chain: retriever | prompt | LLM | output_parser.

Exports:
    get_rag_chain() -> Runnable
"""
from __future__ import annotations

from functools import lru_cache
from typing import Any

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough, Runnable

from app.core.llm import get_llm
from app.rag.retriever import get_retriever

RAG_SYSTEM_PROMPT = """You are a helpful assistant for InfinitePay, a Brazilian fintech company.
Use ONLY the context below to answer the question. If the context does not contain the answer,
say "I don't have specific information about that in my knowledge base."
Do not make up information.

Context:
{context}"""

RAG_HUMAN_TEMPLATE = "{question}"


def _format_docs(docs: list) -> str:
    return "\n\n".join(doc.page_content for doc in docs)


@lru_cache(maxsize=1)
def get_rag_chain() -> Runnable:
    """Return a singleton LCEL chain: retriever | prompt | LLM | str_parser."""
    retriever = get_retriever()
    prompt = ChatPromptTemplate.from_messages([
        ("system", RAG_SYSTEM_PROMPT),
        ("human", RAG_HUMAN_TEMPLATE),
    ])
    llm = get_llm(temperature=0.0)
    chain = (
        {
            "context": retriever | _format_docs,
            "question": RunnablePassthrough(),
        }
        | prompt
        | llm
        | StrOutputParser()
    )
    return chain
