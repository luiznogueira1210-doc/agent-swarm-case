"""
scripts/ingest.py — Standalone ingestion script.
Scrapes InfinitePay URLs, chunks content, embeds with text-embedding-004,
and persists to chroma_db/ (collection: infinitepay_docs).

Usage:
    python scripts/ingest.py
"""
from __future__ import annotations
from dotenv import load_dotenv
load_dotenv()
import os
import sys
import logging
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
]

PERSIST_DIR = str(Path(__file__).parent.parent / "chroma_db")
collection_name = "infinitepay_docs"

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; AgentSwarmBot/1.0; +https://github.com/agent-swarm)"
    )
}

# ── Helpers ───────────────────────────────────────────────────────────────────

def scrape_url(url: str) -> str:
    """Fetch URL and return visible text content."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        # Remove script/style noise
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
        return text
    except Exception as exc:
        logger.warning("Failed to scrape %s: %s", url, exc)
        return ""


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    api_key = os.getenv("GEMINI_API_KEY")
    return GoogleGenerativeAIEmbeddings(
        model="models/gemini-embedding-001",
        google_api_key=api_key,
    )


def run_ingest(force: bool = False) -> int:
    """
    Scrape all URLS, chunk, embed, and persist.
    If force=False, skips if collection already has documents.
    Returns number of documents added (0 if skipped).
    """
    embeddings = get_embeddings()
    vectorstore = Chroma(
        collection_name=collection_name,
        embedding_function=embeddings,
        persist_directory=PERSIST_DIR,
    )

    if not force:
        existing = vectorstore.get()
        if existing and len(existing.get("ids", [])) > 0:
            logger.info(
                "Collection '%s' already has %d documents. Skipping ingest. "
                "Use force=True to re-ingest.",
                collection_name,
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
        raw_text = scrape_url(url)
        if not raw_text:
            continue
        chunks = splitter.create_documents(
            [raw_text],
            metadatas=[{"source": url}],
        )
        all_docs.extend(chunks)
        logger.info("  → %d chunks from %s", len(chunks), url)

    if not all_docs:
        logger.error("No documents scraped. Check network connectivity.")
        return 0

    logger.info("Embedding and persisting %d chunks...", len(all_docs))
    vectorstore.add_documents(all_docs)
    logger.info("Ingest complete. %d documents in '%s'.", len(all_docs), collection_name)
    return len(all_docs)


if __name__ == "__main__":
    added = run_ingest(force="--force" in sys.argv)
    sys.exit(0 if added >= 0 else 1)
