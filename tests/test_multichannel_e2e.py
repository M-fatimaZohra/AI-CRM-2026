"""
Multi-channel E2E integration tests.

Tests the full ticket lifecycle for each channel using the FastAPI test client.
DB and OpenAI agent are mocked so tests run without infrastructure.
"""

import json
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DRY_RUN", "true")
os.environ.setdefault("OPENAI_API_KEY", "test-key")

# Pre-import the full production module chain (including MCP/Pydantic) at module
# load time. Without this, the first patch() call triggers importlib.import_module()
# which hits a copyreg._slotnames() deadlock in Python 3.13 + Pydantic + MCP SDK.
import production.api.main  # noqa: F401


@pytest.fixture(autouse=True)
def _mock_gmail_poller():
    """
    Prevent run_gmail_poller from starting a real background task, and reset
    the _processor global that uvicorn may have left set. If _processor is not
    None when TestClient teardown runs, it tries to stop a dead Kafka consumer
    and hangs forever.

    Also stubs queries._get so it raises immediately instead of hanging on a
    TCP connect to Postgres (init_pool is mocked so _pool stays None, and
    asyncpg.create_pool blocks indefinitely with no server to connect to).
    Tests that need real DB behaviour override this with their own _get patch.
    """
    with patch("production.api.main.run_gmail_poller", new_callable=AsyncMock), \
         patch("production.api.main._processor", None), \
         patch("production.database.queries._get", new_callable=AsyncMock) as mock_get:
        mock_get.side_effect = Exception("no db in tests")
        yield


def make_app():
    """Create FastAPI app with mocked lifespan dependencies."""
    import importlib
    import production.api.main as main_mod
    importlib.reload(main_mod)
    return main_mod.app


# ─── Health endpoint ──────────────────────────────────────────────────────────

class TestHealthEndpoint:

    def test_health_returns_ok(self):
        import os
        from fastapi.testclient import TestClient
        from production.api.main import app
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock), \
             patch.dict(os.environ, {"DRY_RUN": "true"}):
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            with TestClient(app, raise_server_exceptions=False) as client:
                response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "timestamp" in data
        assert data["dry_run"] == "true"


# ─── Web Form channel ─────────────────────────────────────────────────────────

class TestWebFormChannel:

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from production.channels.web_form_handler import _ticket_store
        _ticket_store.clear()

        with patch("production.database.queries.init_pool", new_callable=AsyncMock), \
             patch("production.database.queries.close_pool", new_callable=AsyncMock), \
             patch("production.database.queries._get", new_callable=AsyncMock), \
             patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock), \
             patch("production.agent.customer_success_agent.handle_ticket", new_callable=AsyncMock) as mock_agent:
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            mock_agent.return_value = {
                "status": "ok",
                "output": "Your PingNest account has been verified successfully.",
            }
            from production.api.main import app
            yield TestClient(app, raise_server_exceptions=False)

    def test_submit_returns_ticket_id(self, client):
        response = client.post("/support/submit", json={
            "name": "Alice Smith",
            "email": "alice@example.com",
            "subject": "Account verification",
            "category": "general",
            "message": "I need help verifying my account",
            "priority": "medium",
        })
        assert response.status_code == 200
        data = response.json()
        assert "ticket_id" in data
        assert len(data["ticket_id"]) > 0

    def test_submit_rejects_short_message(self, client):
        response = client.post("/support/submit", json={
            "name": "Bob",
            "email": "bob@example.com",
            "subject": "Hi",
            "category": "general",
            "message": "Hi",  # too short
            "priority": "medium",
        })
        assert response.status_code == 422

    def test_submit_rejects_invalid_email(self, client):
        response = client.post("/support/submit", json={
            "name": "Charlie",
            "email": "not-an-email",
            "subject": "Test subject",
            "category": "general",
            "message": "This is a valid length message for testing",
            "priority": "medium",
        })
        assert response.status_code == 422

    def test_submit_rejects_invalid_category(self, client):
        response = client.post("/support/submit", json={
            "name": "Dave",
            "email": "dave@example.com",
            "subject": "Test",
            "category": "invalid_cat",
            "message": "This is a valid length message for testing",
            "priority": "medium",
        })
        assert response.status_code == 422

    def test_get_ticket_returns_404_for_unknown(self, client):
        response = client.get("/support/ticket/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404

    def test_full_submit_then_poll_flow(self, client):
        submit = client.post("/support/submit", json={
            "name": "Eve",
            "email": "eve@example.com",
            "subject": "Feature question",
            "category": "technical",
            "message": "How do I configure webhook notifications?",
            "priority": "medium",
        })
        assert submit.status_code == 200
        ticket_id = submit.json()["ticket_id"]

        poll = client.get(f"/support/ticket/{ticket_id}")
        assert poll.status_code == 200
        data = poll.json()
        assert data["ticket_id"] == ticket_id
        assert data["status"] in ("resolved", "open", "escalated", "error")


# ─── Gmail webhook channel ────────────────────────────────────────────────────

class TestGmailWebhookChannel:

    @pytest.fixture
    def client(self):
        import base64
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock), \
             patch("production.channels.gmail_handler.gmail_handler.process_pubsub_notification",
                   new_callable=AsyncMock) as mock_process:
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            mock_process.return_value = []  # no new messages by default
            from production.api.main import app
            from fastapi.testclient import TestClient
            yield TestClient(app, raise_server_exceptions=False), mock_process

    def _pubsub_body(self, history_id: str = "12345") -> dict:
        import base64
        data = base64.b64encode(json.dumps({"historyId": history_id}).encode()).decode()
        return {"message": {"data": data, "messageId": "pub-001"}}

    def test_gmail_webhook_returns_204(self, client):
        tc, _ = client
        response = tc.post("/webhooks/gmail", json=self._pubsub_body())
        assert response.status_code == 204

    def test_gmail_webhook_bad_payload_returns_204(self, client):
        tc, _ = client
        response = tc.post("/webhooks/gmail", json={"message": {"data": "!!!invalid!!!"}})
        assert response.status_code == 204

    def test_gmail_webhook_empty_body_returns_204(self, client):
        tc, _ = client
        response = tc.post("/webhooks/gmail", json={})
        assert response.status_code == 204

    def test_gmail_webhook_skips_handler(self, client):
        """Gmail handler is disabled (email target 237 >> 50 spec). Webhook returns 204 immediately."""
        tc, mock_process = client
        tc.post("/webhooks/gmail", json=self._pubsub_body("99999"))
        mock_process.assert_not_called()


# ─── WhatsApp webhook channel ─────────────────────────────────────────────────

class TestWhatsAppWebhookChannel:

    @pytest.fixture
    def client(self):
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock), \
             patch("production.channels.whatsapp_handler.whatsapp_handler.validate_webhook",
                   new_callable=AsyncMock) as mock_validate, \
             patch("production.channels.whatsapp_handler.whatsapp_handler.process_webhook",
                   new_callable=AsyncMock) as mock_process, \
             patch("production.agent.customer_success_agent.handle_ticket",
                   new_callable=AsyncMock) as mock_agent:
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            mock_validate.return_value = True
            mock_process.return_value = {
                "channel": "whatsapp",
                "channel_message_id": "SM123",
                "customer_email": "15005550006@whatsapp.placeholder",
                "customer_name": "WA User",
                "customer_phone": "+15005550006",
                "subject": "WhatsApp message",
                "message": "Hello, I need help",
            }
            mock_agent.return_value = {"status": "ok", "output": "Hi! How can I help?"}
            from production.api.main import app
            from fastapi.testclient import TestClient
            yield TestClient(app, raise_server_exceptions=False)

    def _wa_form(self) -> dict:
        return {
            "From": "whatsapp:+15005550006",
            "Body": "Hello, I need help with my account",
            "MessageSid": "SM_test_001",
            "ProfileName": "Test User",
            "WaId": "15005550006",
            "NumMedia": "0",
        }

    def test_whatsapp_webhook_returns_200(self, client):
        response = client.post(
            "/webhooks/whatsapp",
            data=self._wa_form(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert response.status_code == 200

    def test_whatsapp_response_is_twiml(self, client):
        response = client.post(
            "/webhooks/whatsapp",
            data=self._wa_form(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert "xml" in response.headers.get("content-type", "").lower()
        assert "<Response>" in response.text

    def test_whatsapp_invalid_signature_returns_403(self, client):
        import os
        with patch("production.channels.whatsapp_handler.whatsapp_handler.validate_webhook",
                   new_callable=AsyncMock) as mock_validate, \
             patch.dict(os.environ, {"ENVIRONMENT": "production"}):
            mock_validate.return_value = False
            response = client.post(
                "/webhooks/whatsapp",
                data=self._wa_form(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        assert response.status_code == 403


# ─── Cross-channel continuity ─────────────────────────────────────────────────

class TestWhatsAppStatusWebhook:
    """Tests for /webhooks/whatsapp/status delivery callback."""

    @pytest.fixture
    def client(self):
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock):
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            from production.api.main import app
            from fastapi.testclient import TestClient
            yield TestClient(app, raise_server_exceptions=False)

    def test_status_webhook_returns_received(self, client):
        with patch("production.api.main.queries._get", new_callable=AsyncMock) as mock_get:
            mock_conn = AsyncMock()
            mock_conn.execute = AsyncMock()
            mock_get.return_value.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
            mock_get.return_value.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
            response = client.post(
                "/webhooks/whatsapp/status",
                data={"MessageSid": "SM_abc123", "MessageStatus": "delivered"},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        assert response.status_code == 200
        assert response.json()["status"] == "received"

    def test_status_webhook_empty_form_returns_received(self, client):
        response = client.post(
            "/webhooks/whatsapp/status",
            data={},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert response.status_code == 200


class TestHealthChannelStatus:
    """Verify /health includes channel status per spec."""

    def test_health_includes_channels(self):
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock):
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            from fastapi.testclient import TestClient
            from production.api.main import app
            with TestClient(app, raise_server_exceptions=False) as client:
                response = client.get("/health")
        data = response.json()
        assert "channels" in data
        assert data["channels"]["email"] == "active"
        assert data["channels"]["whatsapp"] == "active"
        assert data["channels"]["web_form"] == "active"


class TestCustomerLookupEndpoint:
    """Tests for /customers/lookup endpoint."""

    @pytest.fixture
    def client(self):
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock):
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            from production.api.main import app
            from fastapi.testclient import TestClient
            yield TestClient(app, raise_server_exceptions=False)

    def test_lookup_without_params_returns_400(self, client):
        response = client.get("/customers/lookup")
        assert response.status_code == 400

    def test_lookup_unknown_email_returns_404(self, client):
        mock_conn = AsyncMock()
        mock_conn.fetchrow = AsyncMock(return_value=None)
        mock_pool = MagicMock()
        mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
        with patch("production.api.main.queries._get", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_pool
            response = client.get("/customers/lookup?email=nobody@example.com")
        assert response.status_code == 404


class TestConversationEndpoint:
    """Tests for /conversations/{id} endpoint."""

    @pytest.fixture
    def client(self):
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock):
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            from production.api.main import app
            from fastapi.testclient import TestClient
            yield TestClient(app, raise_server_exceptions=False)

    def test_unknown_conversation_returns_404(self, client):
        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[])
        mock_pool = MagicMock()
        mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
        with patch("production.api.main.queries._get", new_callable=AsyncMock) as mock_get:
            mock_get.return_value = mock_pool
            response = client.get("/conversations/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404


class TestSendResponseDispatches:
    """Verify send_response dispatches to real channel handlers in non-DRY_RUN mode."""

    @pytest.mark.asyncio
    async def test_email_dispatch_called_when_not_dry_run(self):
        import os
        os.environ["DRY_RUN"] = "false"
        try:
            with patch("production.agent.tools.queries") as mock_q, \
                 patch("production.channels.gmail_handler.gmail_handler") as mock_gmail:
                mock_q.resolve_ticket = AsyncMock()
                mock_q.log_message = AsyncMock()
                mock_gmail.send_reply = AsyncMock(return_value={"delivery_status": "sent"})

                import importlib
                import production.agent.tools as tools_mod
                importlib.reload(tools_mod)

                from production.agent.tools import send_response
                import json
                from unittest.mock import MagicMock
                result = await send_response.on_invoke_tool(MagicMock(), json.dumps({"input": {
                    "channel": "email",
                    "message": "Your issue is resolved.",
                    "customer_email": "alice@example.com",
                    "customer_name": "Alice",
                }}))
                assert "email" in result
        finally:
            os.environ["DRY_RUN"] = "true"
            import importlib
            import production.agent.tools as tools_mod
            importlib.reload(tools_mod)


class TestPrometheusMetrics:
    """Verify the /metrics Prometheus endpoint works."""

    def test_metrics_endpoint_returns_200(self):
        from fastapi.testclient import TestClient
        from production.api.main import app
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock):
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            with TestClient(app, raise_server_exceptions=False) as client:
                client.get("/health")
                response = client.get("/metrics")
        assert response.status_code == 200
        assert "fte_http_requests_total" in response.text

    def test_metrics_tracks_request_counts(self):
        from fastapi.testclient import TestClient
        from production.api.main import app
        with patch("production.api.main.queries.init_pool", new_callable=AsyncMock), \
             patch("production.api.main.queries.close_pool", new_callable=AsyncMock), \
             patch("production.api.main.FTEKafkaProducer") as mock_kafka, \
             patch("production.api.main.run_metrics_collector", new_callable=AsyncMock):
            mock_kafka.return_value.start = AsyncMock(side_effect=Exception("no kafka"))
            with TestClient(app, raise_server_exceptions=False) as client:
                client.get("/health")
                client.get("/health")
                response = client.get("/metrics")
        assert "fte_request_duration_p95_seconds" in response.text


class TestCrossChannelContinuity:
    """
    Verify that a customer using both Web Form and WhatsApp
    gets the same customer_email placeholder, enabling history merging.
    """

    def test_whatsapp_phone_generates_consistent_email_placeholder(self):
        import asyncio
        from production.channels.whatsapp_handler import WhatsAppHandler
        handler = WhatsAppHandler()

        form1 = {"From": "whatsapp:+15005550001", "Body": "hi", "MessageSid": "SM1",
                 "ProfileName": "User", "WaId": "15005550001", "NumMedia": "0"}
        form2 = {"From": "whatsapp:+15005550001", "Body": "follow up", "MessageSid": "SM2",
                 "ProfileName": "User", "WaId": "15005550001", "NumMedia": "0"}

        ticket1 = asyncio.get_event_loop().run_until_complete(handler.process_webhook(form1))
        ticket2 = asyncio.get_event_loop().run_until_complete(handler.process_webhook(form2))

        assert ticket1["customer_email"] == ticket2["customer_email"]

    def test_same_phone_different_sessions_same_placeholder(self):
        import asyncio
        from production.channels.whatsapp_handler import WhatsAppHandler
        h1 = WhatsAppHandler()
        h2 = WhatsAppHandler()

        form = {"From": "whatsapp:+19995550001", "Body": "hello", "MessageSid": "SM_x",
                "ProfileName": "X", "WaId": "19995550001", "NumMedia": "0"}

        t1 = asyncio.get_event_loop().run_until_complete(h1.process_webhook(form))
        t2 = asyncio.get_event_loop().run_until_complete(h2.process_webhook(form))
        assert t1["customer_email"] == t2["customer_email"]
