"""
app/core/startup.py — Auto-ingest guard for cold start.

Called from app/main.py lifespan. If chroma_db/ collection is empty,
runs ingest before the app starts accepting requests.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

PERSIST_DIR = str(Path(__file__).parent.parent.parent / "chroma_db")
COLLECTION_NAME = "infinitepay_docs"


def run_startup_ingest() -> None:
    """
    Check if the Chroma collection has documents. If empty, run ingest.
    Safe to call multiple times (ingest script has its own guard).
    Logs warnings on failure but does NOT raise — the app should start
    even if ingest fails (it can still serve other agents).
    """
    try:
        from langchain_chroma import Chroma
        from langchain_google_genai import GoogleGenerativeAIEmbeddings

        api_key = os.getenv("GEMINI_API_KEY")
        from app.rag.retriever import EMBEDDING_MODEL
        embeddings = GoogleGenerativeAIEmbeddings(
            model=EMBEDDING_MODEL,
            google_api_key=api_key,
        )
        vectorstore = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=embeddings,
            persist_directory=PERSIST_DIR,
        )
        existing = vectorstore.get()
        doc_count = len(existing.get("ids", []))

        if doc_count > 0:
            logger.info(
                "Chroma collection '%s' has %d documents. Skipping auto-ingest.",
                COLLECTION_NAME,
                doc_count,
            )
            return

        logger.info(
            "Chroma collection '%s' is empty. Running auto-ingest...", COLLECTION_NAME
        )
        from scripts.ingest import run_ingest
        added = run_ingest(force=False)
        logger.info("Auto-ingest complete: %d documents added.", added)

    except Exception as exc:
        logger.warning(
            "Startup ingest failed (app will still start): %s", exc
        )
