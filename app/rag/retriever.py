"""
app/rag/retriever.py — Singleton Chroma retriever backed by text-embedding-004.

Exports:
    get_retriever() -> VectorStoreRetriever
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_core.vectorstores import VectorStoreRetriever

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


def get_retriever(k: int = 4) -> VectorStoreRetriever:
    """Return a VectorStoreRetriever for the infinitepay_docs collection."""
    return _get_vectorstore().as_retriever(search_kwargs={"k": k})
