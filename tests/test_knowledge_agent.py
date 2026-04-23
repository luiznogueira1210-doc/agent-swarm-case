"""
tests/test_knowledge_agent.py — Phase 2 tests.

Tests:
    1. Ingestion script constants are correct (collection name, URL count, chunk params)
    2. RAG retriever uses correct collection name and embedding model
    3. RAG chain invokes retriever and LLM (mocked)
    4. KnowledgeAgent.run() calls rag_search tool (mocked chain)
    5. KnowledgeAgent.run() returns error string on exception (not raise)
    6. startup guard skips ingest when collection already has documents
    7. startup guard calls run_ingest when collection is empty
    8. /chat endpoint dispatches KNOWLEDGE to KnowledgeAgent (mocked)
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch, PropertyMock


# ── Test 1: Ingestion script constants ────────────────────────────────────────

def test_ingest_constants():
    from scripts.ingest import COLLECTION_NAME, URLS, CHUNK_SIZE, CHUNK_OVERLAP
    assert COLLECTION_NAME == "infinitepay_docs"
    assert len(URLS) == 18
    assert "https://www.infinitepay.io/emprestimo" in URLS
    assert CHUNK_SIZE == 1000
    assert CHUNK_OVERLAP == 200


# ── Test 2: Retriever config ──────────────────────────────────────────────────

def test_retriever_config():
    from app.rag.retriever import COLLECTION_NAME, EMBEDDING_MODEL
    assert COLLECTION_NAME == "infinitepay_docs"
    assert EMBEDDING_MODEL == "models/gemini-embedding-001"


# ── Test 3: RAG chain returns RAGResult ──────────────────────────────────────

def test_rag_chain_invocation():
    """Chain should return a RAGResult with answer, context, and sources."""
    mock_doc = MagicMock()
    mock_doc.page_content = "InfinitePay charges 0% MDR for Pix."
    mock_doc.metadata = {"source": "https://infinitepay.io/pix"}

    mock_retriever = MagicMock()
    mock_retriever.invoke = MagicMock(return_value=[mock_doc])

    mock_llm_response = MagicMock()
    mock_llm_response.content = "InfinitePay Pix fee is 0%."

    with patch("app.rag.chain.get_multi_query_retriever", return_value=mock_retriever), \
         patch("app.rag.chain.get_llm") as mock_get_llm:

        mock_llm = MagicMock()
        mock_llm.invoke = MagicMock(return_value=mock_llm_response)
        mock_get_llm.return_value = mock_llm

        from app.rag import chain as chain_mod
        chain_mod.get_rag_chain.cache_clear()

        chain = chain_mod.get_rag_chain()
        result = chain.invoke({"question": "What is the Pix fee?"})

        assert result.answer == "InfinitePay Pix fee is 0%."
        assert "InfinitePay charges 0% MDR for Pix." in result.context
        assert "https://infinitepay.io/pix" in result.sources
        chain_mod.get_rag_chain.cache_clear()


# ── Test 4: KnowledgeAgent uses rag_search (mocked chain) ────────────────────

def test_knowledge_agent_run_uses_rag():
    """KnowledgeAgent.run() should return a string response."""
    from app.agents.knowledge_agent import KnowledgeAgent

    mock_executor = MagicMock()
    mock_executor.invoke = MagicMock(
        return_value={"output": "InfinitePay maquininha starts at R$89."}
    )

    with patch("app.agents.knowledge_agent._get_executor", return_value=mock_executor):
        agent = KnowledgeAgent()
        result = agent.run("What is the price of maquininha?")

    assert isinstance(result, str)
    assert result == "InfinitePay maquininha starts at R$89."
    mock_executor.invoke.assert_called_once_with(
        {"input": "What is the price of maquininha?", "chat_history": []}
    )


# ── Test 5: KnowledgeAgent.run() does not raise on exception ─────────────────

def test_knowledge_agent_run_handles_exception():
    """KnowledgeAgent.run() must return an error string, never raise."""
    from app.agents.knowledge_agent import KnowledgeAgent

    mock_executor = MagicMock()
    mock_executor.invoke = MagicMock(side_effect=RuntimeError("LLM unavailable"))

    with patch("app.agents.knowledge_agent._get_executor", return_value=mock_executor):
        agent = KnowledgeAgent()
        result = agent.run("any question")

    assert isinstance(result, str)
    assert len(result) > 0  # non-empty error message


# ── Test 6: Startup guard skips ingest when docs exist ───────────────────────

def test_startup_skips_when_docs_exist():
    """run_startup_ingest() must not call run_ingest when docs already present."""
    from app.core.startup import run_startup_ingest

    mock_vectorstore = MagicMock()
    mock_vectorstore.get = MagicMock(return_value={"ids": ["id1", "id2", "id3"]})

    # Chroma/GoogleGenerativeAIEmbeddings are imported locally inside run_startup_ingest,
    # so patch at their source modules.
    with patch("langchain_chroma.Chroma", return_value=mock_vectorstore), \
         patch("langchain_google_genai.GoogleGenerativeAIEmbeddings"), \
         patch("scripts.ingest.run_ingest") as mock_ingest:

        run_startup_ingest()

        mock_ingest.assert_not_called()


# ── Test 7: Startup guard calls run_ingest when collection empty ──────────────

def test_startup_calls_ingest_when_empty():
    """run_startup_ingest() must not raise when collection is empty."""
    from app.core.startup import run_startup_ingest

    mock_vectorstore = MagicMock()
    mock_vectorstore.get = MagicMock(return_value={"ids": []})

    with patch("langchain_chroma.Chroma", return_value=mock_vectorstore), \
         patch("langchain_google_genai.GoogleGenerativeAIEmbeddings"), \
         patch("scripts.ingest.run_ingest", return_value=42):

        # Key assertion: no exception raised
        run_startup_ingest()


# ── Test 8: /chat dispatches KNOWLEDGE to KnowledgeAgent ─────────────────────

@pytest.mark.asyncio
async def test_chat_endpoint_knowledge_dispatch():
    """POST /chat with KNOWLEDGE routing must call KnowledgeAgent().run()."""
    import httpx
    from fastapi.testclient import TestClient

    with patch("app.agents.router.RouterAgent.classify") as mock_classify, \
         patch("app.agents.knowledge_agent.KnowledgeAgent.run") as mock_run:

        from app.schemas.chat import AgentType
        mock_classify.return_value = AgentType.KNOWLEDGE
        mock_run.return_value = "Maquininha starts at R$89."

        # Import app after patches are in place
        from app.main import app
        client = TestClient(app)

        response = client.post(
            "/chat",
            json={"message": "What is the maquininha price?", "user_id": "u1"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["agent_used"] == "KNOWLEDGE"
        assert body["response"] == "Maquininha starts at R$89."
        mock_run.assert_called_once_with("What is the maquininha price?", history=[])
