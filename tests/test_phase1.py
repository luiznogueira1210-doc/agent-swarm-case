import os
import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient, ASGITransport


@pytest.fixture(scope="module")
def app():
    from app.main import app as fastapi_app
    return fastapi_app


@pytest_asyncio.fixture
async def client(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


class TestHealth:
    @pytest.mark.asyncio
    async def test_get_health_returns_ok(self, client):
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


class TestChat:
    @pytest.mark.asyncio
    async def test_post_chat_valid_payload_knowledge_agent(self, client):
        with patch("app.api.chat.RouterAgent") as mock_router_cls:
            mock_router = MagicMock()
            mock_router.classify.return_value = "KNOWLEDGE"
            mock_router_cls.return_value = mock_router

            payload = {"message": "What is our refund policy?", "user_id": "user-001"}
            response = await client.post("/chat", json=payload)

        assert response.status_code == 200
        body = response.json()
        assert body["agent_used"] == "KNOWLEDGE"
        assert body["response"] != ""
        assert "metadata" in body

    @pytest.mark.asyncio
    async def test_post_chat_missing_fields_returns_422(self, client):
        response = await client.post("/chat", json={})
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_post_chat_llm_failure_returns_503(self, client):
        with patch("app.api.chat.RouterAgent") as mock_router_cls:
            mock_router = MagicMock()
            mock_router.classify.side_effect = Exception("LLM unavailable")
            mock_router_cls.return_value = mock_router

            payload = {"message": "Hello", "user_id": "user-002"}
            response = await client.post("/chat", json=payload)

        assert response.status_code == 503


class TestChatResponseSchema:
    def test_chat_response_serializes_agent_used_as_string(self):
        from app.schemas.chat import AgentType, ChatResponse

        resp = ChatResponse(agent_used=AgentType.KNOWLEDGE, response="x")
        data = resp.model_dump()
        assert data["agent_used"] == "KNOWLEDGE"
        assert isinstance(data["agent_used"], str)

    def test_chat_response_default_metadata_is_empty_dict(self):
        from app.schemas.chat import AgentType, ChatResponse

        resp = ChatResponse(agent_used=AgentType.CUSTOMER_SUPPORT, response="hello")
        data = resp.model_dump()
        assert data["metadata"] == {}

    def test_chat_request_requires_message_and_user_id(self):
        from app.schemas.chat import ChatRequest
        import pydantic

        with pytest.raises(pydantic.ValidationError):
            ChatRequest(message="hi")

        req = ChatRequest(message="hi", user_id="u1")
        assert req.message == "hi"
        assert req.user_id == "u1"

    def test_agent_type_enum_values(self):
        from app.schemas.chat import AgentType

        assert AgentType.KNOWLEDGE.value == "KNOWLEDGE"
        assert AgentType.CUSTOMER_SUPPORT.value == "CUSTOMER_SUPPORT"
        assert AgentType.CUSTOM.value == "CUSTOM"
        assert AgentType.ESCALATION.value == "ESCALATION"


class TestLLMInitialization:
    def test_get_llm_raises_runtime_error_without_credentials(self):
        env_backup = {}
        keys_to_remove = ["GEMINI_API_KEY", "GOOGLE_APPLICATION_CREDENTIALS"]
        for key in keys_to_remove:
            env_backup[key] = os.environ.pop(key, None)

        try:
            from app.core import llm as llm_module
            import importlib
            importlib.reload(llm_module)

            with pytest.raises(RuntimeError):
                llm_module.get_llm()
        finally:
            for key, val in env_backup.items():
                if val is not None:
                    os.environ[key] = val


class TestOnePasswordIntegration:
    @pytest.mark.asyncio
    async def test_use_1password_true_calls_get_secret(self, client):
        with patch.dict(os.environ, {"USE_1PASSWORD": "true", "GEMINI_API_KEY": ""}):
            with patch("connectors.onepassword_connector.OnePasswordConnector.get_secret") as mock_get_secret:
                mock_get_secret.return_value = "fake-api-key"

                with patch("app.core.llm.OnePasswordConnector") as mock_connector_cls:
                    mock_connector = MagicMock()
                    mock_connector.get_secret.return_value = "fake-api-key"
                    mock_connector_cls.return_value = mock_connector

                    with patch("app.core.llm.asyncio") as mock_asyncio:
                        mock_asyncio.run.return_value = "fake-api-key"

                        with patch("app.core.llm.get_llm") as mock_get_llm:
                            mock_get_llm.return_value = MagicMock()

                            with patch("app.api.chat.RouterAgent") as mock_router_cls:
                                mock_router = MagicMock()
                                mock_router.classify.return_value = "KNOWLEDGE"
                                mock_router_cls.return_value = mock_router

                                payload = {"message": "test", "user_id": "user-003"}
                                response = await client.post("/chat", json=payload)

                        mock_asyncio.run.assert_called()
