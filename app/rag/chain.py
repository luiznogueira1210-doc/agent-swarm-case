"""
app/rag/chain.py — LCEL retrieval chain: retriever | prompt | LLM | RAGResult.

Exports:
    get_rag_chain() -> Runnable[dict, RAGResult]
    RAGResult
"""
from __future__ import annotations

from functools import lru_cache

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnablePassthrough, Runnable
from pydantic import BaseModel

from app.core.llm import get_llm
from app.rag.retriever import get_multi_query_retriever

RAG_SYSTEM_PROMPT = """You are a helpful assistant for InfinitePay, a Brazilian fintech company.
Use ONLY the context below to answer the question. If the context does not contain the answer,
say "I don't have specific information about that in my knowledge base."
Do not make up information.

Context:
{context}"""

RAG_HUMAN_TEMPLATE = "{question}"


class RAGResult(BaseModel):
    answer: str
    context: str   # formatted chunks passed to the LLM
    sources: list[str]  # unique source URLs from chunk metadata


def _deduplicate_docs(docs: list) -> list:
    seen = set()
    unique = []
    for doc in docs:
        h = hash(doc.page_content[:100])
        if h not in seen:
            seen.add(h)
            unique.append(doc)
    return unique


def _format_docs(docs: list) -> str:
    parts = []
    for doc in docs:
        source = doc.metadata.get("source", "")
        header = f"[Fonte: {source}]" if source else ""
        parts.append(f"{header}\n{doc.page_content}".strip())
    return "\n\n---\n\n".join(parts)


@lru_cache(maxsize=1)
def get_rag_chain() -> Runnable:
    """Return a singleton LCEL chain that produces RAGResult."""
    retriever = get_multi_query_retriever()
    llm = get_llm(temperature=0.0)
    answer_prompt = ChatPromptTemplate.from_messages([
        ("system", RAG_SYSTEM_PROMPT),
        ("human", RAG_HUMAN_TEMPLATE),
    ])

    chain = (
        RunnablePassthrough.assign(
            context=lambda x: _deduplicate_docs(retriever.invoke(x["question"]))
        )
        | RunnablePassthrough.assign(
            formatted_context=lambda x: _format_docs(x["context"]),
            sources=lambda x: [doc.metadata.get("source", "") for doc in x["context"]],
        )
        | RunnablePassthrough.assign(
            answer=lambda x: (
                llm.invoke(
                    answer_prompt.format_messages(
                        context=x["formatted_context"],
                        question=x["question"],
                    )
                )
            ).content
        )
        | RunnableLambda(
            lambda x: RAGResult(
                answer=x["answer"],
                context=x["formatted_context"],
                sources=list(set(s for s in x["sources"] if s)),
            )
        )
    )
    return chain
