"""
Agent unit tests — tools behavior with mocked DB and OpenAI.
"""

import json
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DRY_RUN", "true")
os.environ.setdefault("OPENAI_API_KEY", "test-key")

# @function_tool wraps functions into FunctionTool objects.
# Call on_invoke_tool(ctx, json_str) to invoke them in tests.

def _mock_ctx():
    # Plain MagicMock — auto-satisfies any attribute the SDK tracing code accesses
    return MagicMock()


# ─── analyze_sentiment tool ──────────────────────────────────────────────────

class TestAnalyzeSentimentTool:

    @pytest.mark.asyncio
    async def test_hostile_message_returns_escalate_true(self):
        """Angry CAPS message → score < 0.3, escalate=True."""
        mock_response = MagicMock()
        mock_response.choices[0].message.content = '{"score": 0.05, "label": "hostile"}'
        with patch("production.agent.tools._get_openai") as mock_get:
            mock_get.return_value.chat.completions.create = AsyncMock(return_value=mock_response)
            from production.agent.tools import analyze_sentiment
            result = await analyze_sentiment.on_invoke_tool(
                _mock_ctx(),
                json.dumps({"input": {"message": "THIS IS RIDICULOUS! Your product is completely USELESS!"}}),
            )
            data = json.loads(result)
            assert data["score"] < 0.3
            assert data["label"] == "hostile"
            assert data["escalate"] is True

    @pytest.mark.asyncio
    async def test_positive_message_returns_escalate_false(self):
        """Happy customer → score > 0.5, escalate=False."""
        mock_response = MagicMock()
        mock_response.choices[0].message.content = '{"score": 0.92, "label": "positive"}'
        with patch("production.agent.tools._get_openai") as mock_get:
            mock_get.return_value.chat.completions.create = AsyncMock(return_value=mock_response)
            from production.agent.tools import analyze_sentiment
            result = await analyze_sentiment.on_invoke_tool(
                _mock_ctx(),
                json.dumps({"input": {"message": "Hi, I just wanted to know how to reset my password please."}}),
            )
            data = json.loads(result)
            assert data["score"] > 0.5
            assert data["escalate"] is False

    @pytest.mark.asyncio
    async def test_legal_threat_returns_escalate_true(self):
        """Legal keyword → score < 0.3, escalate=True."""
        mock_response = MagicMock()
        mock_response.choices[0].message.content = '{"score": 0.1, "label": "hostile"}'
        with patch("production.agent.tools._get_openai") as mock_get:
            mock_get.return_value.chat.completions.create = AsyncMock(return_value=mock_response)
            from production.agent.tools import analyze_sentiment
            result = await analyze_sentiment.on_invoke_tool(
                _mock_ctx(),
                json.dumps({"input": {"message": "I will contact my lawyer and sue your company."}}),
            )
            data = json.loads(result)
            assert data["escalate"] is True

    @pytest.mark.asyncio
    async def test_neutral_message_mid_range_score(self):
        """Factual question → score ~0.5, escalate=False."""
        mock_response = MagicMock()
        mock_response.choices[0].message.content = '{"score": 0.55, "label": "neutral"}'
        with patch("production.agent.tools._get_openai") as mock_get:
            mock_get.return_value.chat.completions.create = AsyncMock(return_value=mock_response)
            from production.agent.tools import analyze_sentiment
            result = await analyze_sentiment.on_invoke_tool(
                _mock_ctx(),
                json.dumps({"input": {"message": "How do I connect Gmail to PingNest?"}}),
            )
            data = json.loads(result)
            assert 0.3 <= data["score"] <= 0.8
            assert data["escalate"] is False

    @pytest.mark.asyncio
    async def test_falls_back_to_keywords_when_llm_fails(self):
        """If OpenAI call fails, keyword heuristic is used — no crash."""
        with patch("production.agent.tools._get_openai") as mock_get:
            mock_get.return_value.chat.completions.create = AsyncMock(
                side_effect=Exception("OpenAI timeout")
            )
            from production.agent.tools import analyze_sentiment
            result = await analyze_sentiment.on_invoke_tool(
                _mock_ctx(),
                json.dumps({"input": {"message": "THIS IS RIDICULOUS sue you terrible service"}}),
            )
            data = json.loads(result)
            assert "score" in data
            assert "label" in data
            assert "escalate" in data
            assert data["method"] == "keyword_fallback"


# ─── create_ticket tool ───────────────────────────────────────────────────────

class TestCreateTicketTool:

    @pytest.mark.asyncio
    async def test_returns_ticket_id_on_success(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.create_ticket = AsyncMock(return_value={
                "ticket_id": "abc-123",
                "customer_id": "cust-456",
            })
            from production.agent.tools import create_ticket
            result = await create_ticket.on_invoke_tool(_mock_ctx(), json.dumps({"input": {
                "customer_email": "alice@example.com",
                "customer_name": "Alice",
                "channel": "web_form",
                "subject": "Login issue",
                "message": "I cannot log in",
            }}))
            data = json.loads(result)
            assert data["ticket_id"] == "abc-123"

    @pytest.mark.asyncio
    async def test_returns_error_json_on_db_failure(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.create_ticket = AsyncMock(side_effect=Exception("DB down"))
            from production.agent.tools import create_ticket
            result = await create_ticket.on_invoke_tool(_mock_ctx(), json.dumps({"input": {
                "customer_email": "b@b.com",
                "customer_name": "Bob",
                "channel": "email",
                "subject": "Test",
                "message": "test msg",
            }}))
            data = json.loads(result)
            assert "error" in data


# ─── get_customer_history tool ────────────────────────────────────────────────

class TestGetCustomerHistoryTool:

    @pytest.mark.asyncio
    async def test_returns_history_as_json(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.get_customer_history = AsyncMock(return_value=[
                {"ticket_id": "t1", "subject": "Old issue", "status": "resolved"}
            ])
            from production.agent.tools import get_customer_history
            result = await get_customer_history.on_invoke_tool(
                _mock_ctx(), json.dumps({"input": {"customer_email": "alice@example.com"}})
            )
            data = json.loads(result)
            assert isinstance(data, list)
            assert data[0]["ticket_id"] == "t1"

    @pytest.mark.asyncio
    async def test_returns_no_prior_contact_when_empty(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.get_customer_history = AsyncMock(return_value=[])
            from production.agent.tools import get_customer_history
            result = await get_customer_history.on_invoke_tool(
                _mock_ctx(), json.dumps({"input": {"customer_email": "new@user.com"}})
            )
            assert "No prior contact" in result

    @pytest.mark.asyncio
    async def test_returns_no_history_on_db_failure(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.get_customer_history = AsyncMock(side_effect=Exception("timeout"))
            from production.agent.tools import get_customer_history
            result = await get_customer_history.on_invoke_tool(
                _mock_ctx(), json.dumps({"input": {"customer_email": "x@x.com"}})
            )
            assert "No history" in result


# ─── search_knowledge_base tool ───────────────────────────────────────────────

class TestSearchKnowledgeBaseTool:

    @pytest.mark.asyncio
    async def test_formats_results_with_title_and_content(self):
        with patch("production.agent.tools.queries") as mock_q, \
             patch("production.agent.tools._embed", new_callable=AsyncMock) as mock_embed:
            mock_embed.return_value = [0.1] * 1536
            mock_q.search_kb = AsyncMock(return_value=[
                {"title": "Password Reset", "content": "Go to settings...", "similarity": 0.85}
            ])
            from production.agent.tools import search_knowledge_base
            result = await search_knowledge_base.on_invoke_tool(
                _mock_ctx(), json.dumps({"input": {"query": "reset password"}})
            )
            assert "Password Reset" in result
            assert "Go to settings" in result

    @pytest.mark.asyncio
    async def test_returns_no_results_message_when_empty(self):
        with patch("production.agent.tools.queries") as mock_q, \
             patch("production.agent.tools._embed", new_callable=AsyncMock) as mock_embed:
            mock_embed.return_value = [0.0] * 1536
            mock_q.search_kb = AsyncMock(return_value=[])
            from production.agent.tools import search_knowledge_base
            result = await search_knowledge_base.on_invoke_tool(
                _mock_ctx(), json.dumps({"input": {"query": "xyznonexistentquery"}})
            )
            assert "No relevant documentation" in result

    @pytest.mark.asyncio
    async def test_returns_unavailable_on_embed_failure(self):
        with patch("production.agent.tools._embed", new_callable=AsyncMock) as mock_embed:
            mock_embed.side_effect = Exception("OpenAI down")
            from production.agent.tools import search_knowledge_base
            result = await search_knowledge_base.on_invoke_tool(
                _mock_ctx(), json.dumps({"input": {"query": "something"}})
            )
            assert "unavailable" in result.lower()


# ─── escalate_to_human tool ───────────────────────────────────────────────────

class TestEscalateToHumanTool:

    @pytest.mark.asyncio
    async def test_escalates_with_ticket_id(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.escalate_ticket = AsyncMock()
            from production.agent.tools import escalate_to_human
            result = await escalate_to_human.on_invoke_tool(_mock_ctx(), json.dumps({"input": {
                "reason": "pricing_inquiry",
                "to": "billing-team",
                "ticket_id": "t-001",
            }}))
            assert "billing-team" in result
            assert "pricing_inquiry" in result
            mock_q.escalate_ticket.assert_called_once()

    @pytest.mark.asyncio
    async def test_escalates_without_ticket_id(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.escalate_ticket = AsyncMock()
            from production.agent.tools import escalate_to_human
            result = await escalate_to_human.on_invoke_tool(_mock_ctx(), json.dumps({"input": {
                "reason": "refund_request",
                "to": "finance-team",
            }}))
            assert "finance-team" in result
            mock_q.escalate_ticket.assert_not_called()

    @pytest.mark.asyncio
    async def test_still_returns_result_on_db_error(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.escalate_ticket = AsyncMock(side_effect=Exception("DB error"))
            from production.agent.tools import escalate_to_human
            result = await escalate_to_human.on_invoke_tool(_mock_ctx(), json.dumps({"input": {
                "reason": "legal_threat",
                "to": "legal-team",
                "ticket_id": "t-002",
            }}))
            assert "legal-team" in result


# ─── send_response tool ───────────────────────────────────────────────────────

class TestSendResponseTool:

    @pytest.mark.asyncio
    async def test_dry_run_returns_sent_confirmation(self):
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.resolve_ticket = AsyncMock()
            mock_q.log_message = AsyncMock()
            from production.agent.tools import send_response
            result = await send_response.on_invoke_tool(_mock_ctx(), json.dumps({"input": {
                "channel": "web_form",
                "message": "Your issue has been resolved.",
                "customer_email": "user@example.com",
                "customer_name": "User",
                "ticket_id": "t-003",
            }}))
            assert "web_form" in result
            assert "chars" in result

    @pytest.mark.asyncio
    async def test_stores_response_in_response_store(self):
        import uuid
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.resolve_ticket = AsyncMock()
            mock_q.log_message = AsyncMock()
            from production.agent.tools import send_response, _request_token, _response_store
            token = str(uuid.uuid4())
            _request_token.set(token)
            await send_response.on_invoke_tool(_mock_ctx(), json.dumps({"input": {
                "channel": "email",
                "message": "Hi there, your account is fixed.",
                "customer_email": "bob@example.com",
                "customer_name": "Bob",
            }}))
            assert token in _response_store
            assert "account is fixed" in _response_store.pop(token)

    @pytest.mark.asyncio
    async def test_whatsapp_response_is_formatted(self):
        import uuid
        with patch("production.agent.tools.queries") as mock_q:
            mock_q.resolve_ticket = AsyncMock()
            mock_q.log_message = AsyncMock()
            from production.agent.tools import send_response, _request_token, _response_store
            token = str(uuid.uuid4())
            _request_token.set(token)
            long_msg = "word " * 100  # will be truncated by formatter
            await send_response.on_invoke_tool(_mock_ctx(), json.dumps({"input": {
                "channel": "whatsapp",
                "message": long_msg,
                "customer_email": "wa@example.com",
                "customer_name": "WA User",
            }}))
            stored = _response_store.pop(token, "")
            assert len(stored) <= 300
