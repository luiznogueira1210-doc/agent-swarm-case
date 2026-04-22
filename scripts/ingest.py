"""
scripts/ingest.py — Standalone ingestion script.
Scrapes InfinitePay URLs, chunks content, embeds with gemini-embedding-001,
and persists to chroma_db/ (collection: infinitepay_docs).

Usage:
    python scripts/ingest.py           # skip if already ingested
    python scripts/ingest.py --force   # wipe and re-ingest
"""
from __future__ import annotations

import os
import sys
import logging
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────
URLS = [
    "https://www.infinitepay.io/",
    "https://www.infinitepay.io/maquininha",
    "https://www.infinitepay.io/pdv",
    "https://www.infinitepay.io/link-de-pagamento",
    "https://www.infinitepay.io/conta-digital",
    "https://www.infinitepay.io/gestao-de-cobranca",
    "https://www.infinitepay.io/tap-to-pay",
    "https://www.infinitepay.io/emprestimo",
    "https://www.infinitepay.io/maquininha-celular",
    "https://www.infinitepay.io/receba-na-hora",
    "https://www.infinitepay.io/gestao-de-cobranca-2",
    "https://www.infinitepay.io/loja-online",
    "https://www.infinitepay.io/boleto",
    "https://www.infinitepay.io/pix",
    "https://www.infinitepay.io/pix-parcelado",
    "https://www.infinitepay.io/cartao",
    "https://www.infinitepay.io/rendimento",
    "https://www.infinitepay.io/conta-pj",
]

PERSIST_DIR = str(Path(__file__).parent.parent / "chroma_db")
COLLECTION_NAME = "infinitepay_docs"

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; AgentSwarmBot/1.0; +https://github.com/agent-swarm)"
    )
}

# ── Helpers ───────────────────────────────────────────────────────────────────

def clean_text(text: str) -> str:
    lines = [l for l in text.split("\n") if l.strip()]  
    result = []
    i = 0
    while i < len(lines):
        window = "\n".join(result[-20:])
        if lines[i].strip() and lines[i].strip() in window:
            i += 1
            continue
        result.append(lines[i])
        i += 1
    return "\n".join(result)


def scrape_url(url: str) -> str:
    """Fetch URL and return cleaned visible text content."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
            tag.decompose()
        raw = soup.get_text(separator="\n", strip=True)
        return clean_text(raw)  # deduplicate carousel noise before returning
    except Exception as exc:
        logger.warning("Failed to scrape %s: %s", url, exc)
        return ""


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    api_key = os.getenv("GEMINI_API_KEY")
    from app.rag.retriever import EMBEDDING_MODEL
    return GoogleGenerativeAIEmbeddings(
        model=EMBEDDING_MODEL,
        google_api_key=api_key,
        client_options={"api_endpoint": "generativelanguage.googleapis.com"},
    )


def run_ingest(force: bool = False) -> int:
    """
    Scrape all URLS, chunk, embed, and persist.
    If force=False, skips if collection already has documents.
    Returns number of documents added (0 if skipped).
    """
    embeddings = get_embeddings()
    vectorstore = Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=embeddings,
        persist_directory=PERSIST_DIR,
    )
    
    if force:
        vectorstore.delete_collection()
        vectorstore = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=embeddings,
            persist_directory=PERSIST_DIR,
        )

    if not force:
        existing = vectorstore.get()
        if existing and len(existing.get("ids", [])) > 0:
            logger.info(
                "Collection '%s' already has %d documents. Skipping ingest. "
                "Use --force to re-ingest.",
                COLLECTION_NAME,
                len(existing["ids"]),
            )
            return 0

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )

    all_docs = []
    for url in URLS:
        logger.info("Scraping %s", url)
        text = scrape_url(url)
        if not text:
            continue
        chunks = splitter.create_documents(
            [text],
            metadatas=[{"source": url}],
        )
        all_docs.extend(chunks)
        logger.info("  → %d chunks from %s", len(chunks), url)

    if not all_docs:
        logger.error("No documents scraped. Check network connectivity.")
        return 0

    logger.info("Embedding and persisting %d chunks...", len(all_docs))
    batch_size = 50
    for i in range(0, len(all_docs), batch_size):
        batch = all_docs[i:i + batch_size]
        delay = 65
        for attempt in range(5):
            try:
                vectorstore.add_documents(batch)
                break
            except Exception as exc:
                if attempt == 4:
                    raise
                logger.warning("Embedding batch failed (attempt %d/5), retrying in %ds: %s", attempt + 1, delay, exc)
                time.sleep(delay)
                delay *= 2
        logger.info("  → embedded %d/%d chunks", min(i + batch_size, len(all_docs)), len(all_docs))
        if i + batch_size < len(all_docs):
            time.sleep(65)
    logger.info("Ingest complete. %d documents in '%s'.", len(all_docs), COLLECTION_NAME)
    return len(all_docs)


if __name__ == "__main__":
    added = run_ingest(force="--force" in sys.argv)
    sys.exit(0 if added >= 0 else 1)