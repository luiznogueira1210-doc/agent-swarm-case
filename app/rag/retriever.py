"""
app/rag/retriever.py — Hybrid retriever: 60% vector similarity + 40% BM25 keyword search.

Exports:
    get_retriever() -> EnsembleRetriever
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.retrievers import BM25Retriever
from langchain_classic.retrievers import EnsembleRetriever, MultiQueryRetriever
from langchain_classic.retrievers.multi_query import LineListOutputParser
from langchain_core.documents import Document
from langchain_core.prompts import PromptTemplate

PERSIST_DIR = str(Path(__file__).parent.parent.parent / "chroma_db")
COLLECTION_NAME = "infinitepay_docs"
EMBEDDING_MODEL = "models/gemini-embedding-001"


def _get_embeddings() -> GoogleGenerativeAIEmbeddings:
    api_key = os.getenv("GEMINI_API_KEY")
    return GoogleGenerativeAIEmbeddings(
        model=EMBEDDING_MODEL,
        google_api_key=api_key,
    )


@lru_cache(maxsize=1)
def _get_vectorstore() -> Chroma:
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=_get_embeddings(),
        persist_directory=PERSIST_DIR,
    )


def _get_all_docs() -> List[Document]:
    """Load all documents from the persisted Chroma collection for BM25 indexing."""
    vectorstore = _get_vectorstore()
    result = vectorstore.get(include=["documents", "metadatas"])
    docs = []
    for text, metadata in zip(result["documents"], result["metadatas"]):
        docs.append(Document(page_content=text, metadata=metadata or {}))
    return docs


def get_multi_query_retriever() -> MultiQueryRetriever:
    """Return a MultiQueryRetriever that expands each query into 3 variations."""
    from app.core.llm import get_llm
    from app.core.prompts import QUERY_EXPANSION_PROMPT

    base_retriever = get_retriever()
    llm = get_llm(temperature=0.0)
    prompt = PromptTemplate(input_variables=["question"], template=QUERY_EXPANSION_PROMPT)
    output_parser = LineListOutputParser()
    llm_chain = prompt | llm | output_parser
    return MultiQueryRetriever(retriever=base_retriever, llm_chain=llm_chain)


def get_retriever(k: int = 6) -> EnsembleRetriever:
    """Return a hybrid EnsembleRetriever (60% semantic, 40% BM25 keyword)."""
    vectorstore = _get_vectorstore()

    vector_retriever = vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs={"k": k},
    )

    docs = _get_all_docs()
    bm25_retriever = BM25Retriever.from_documents(docs, k=k)

    return EnsembleRetriever(
        retrievers=[vector_retriever, bm25_retriever],
        weights=[0.6, 0.4],
    )
