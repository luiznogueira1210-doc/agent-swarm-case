"""
scripts/ingest.py — Standalone ingestion script.
Scrapes InfinitePay URLs, chunks content, enriches each chunk with a
page-level summary header, embeds with gemini-embedding-001, and persists
to chroma_db/ (collection: infinitepay_docs).

Usage:
    python scripts/ingest.py           # skip if already ingested
    python scripts/ingest.py --force   # wipe and re-ingest
"""
from __future__ import annotations

import os
import sys
import logging
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_core.documents import Document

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


def scrape_url(url: str) -> tuple[str, str]:
    """Fetch URL and return (cleaned_text, page_title)."""
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        title_tag = soup.find("title")
        page_title = title_tag.get_text(strip=True) if title_tag else url
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
            tag.decompose()
        raw = soup.get_text(separator="\n", strip=True)
        return clean_text(raw), page_title
    except Exception as exc:
        logger.warning("Failed to scrape %s: %s", url, exc)
        return "", ""


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    api_key = os.getenv("GEMINI_API_KEY")
    from app.rag.retriever import EMBEDDING_MODEL
    return GoogleGenerativeAIEmbeddings(
        model=EMBEDDING_MODEL,
        google_api_key=api_key,
        client_options={"api_endpoint": "generativelanguage.googleapis.com"},
    )


def summarize_page(text: str, url: str) -> str:
    """Generate a 2-3 sentence summary of the page using the LLM."""
    try:
        from app.core.llm import get_llm
        llm = get_llm(temperature=0.0)
        prompt = (
            f"Summarize the following web page content in 2-3 sentences. "
            f"Focus on what products or services are described and their key benefits. "
            f"Page URL: {url}\n\nContent:\n{text[:3000]}"
        )
        result = llm.invoke(prompt)
        return result.content.strip() if hasattr(result, "content") else str(result).strip()
    except Exception as exc:
        logger.warning("Failed to summarize %s: %s", url, exc)
        return ""


def run_ingest(force: bool = False) -> int:
    """
    Scrape all URLS, chunk, enrich with context headers, embed, and persist.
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

    all_docs: list[Document] = []
    for url in URLS:
        logger.info("Scraping %s", url)
        text, page_title = scrape_url(url)
        if not text:
            continue

        logger.info("  Summarizing %s", url)
        page_summary = summarize_page(text, url)

        raw_chunks = splitter.create_documents([text])
        for chunk_index, chunk in enumerate(raw_chunks):
            if page_summary:
                enriched_content = (
                    f"[Fonte: {url} | {page_summary}]\n\n{chunk.page_content}"
                )
            else:
                enriched_content = f"[Fonte: {url}]\n\n{chunk.page_content}"

            enriched_doc = Document(
                page_content=enriched_content,
                metadata={
                    "source": url,
                    "page_title": page_title,
                    "chunk_index": chunk_index,
                },
            )
            all_docs.append(enriched_doc)

        logger.info("  → %d chunks from %s", len(raw_chunks), url)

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
                logger.warning(
                    "Embedding batch failed (attempt %d/5), retrying in %ds: %s",
                    attempt + 1, delay, exc,
                )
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
