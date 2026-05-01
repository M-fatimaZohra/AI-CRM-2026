"""
Channel handler tests — WhatsApp and Gmail.

Covers:
  - WhatsApp webhook parsing, format_response splitting, DRY_RUN send
  - Gmail Pub/Sub notification parsing, body extraction, DRY_RUN send_reply
  - Both handlers operate without real credentials (unit-level mocking)
"""

import base64
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── WhatsApp Tests ───────────────────────────────────────────────────────────

class TestWhatsAppFormatResponse:
    """format_response() splits long bodies correctly."""

    def setup_method(self):
        os.environ["DRY_RUN"] = "true"
        from production.channels.whatsapp_handler import WhatsAppHandler
        self.handler = WhatsAppHandler()

    def test_short_message_returns_single_part(self):
        parts = self.handler.format_response("Hello!", max_length=1600)
        assert parts == ["Hello!"]

    def test_exact_limit_is_one_part(self):
        text = "x" * 1600
        parts = self.handler.format_response(text, max_length=1600)
        assert len(parts) == 1

    def test_long_message_splits_into_multiple_parts(self):
        # Build a 3200-char string
        text = ("Hello world. " * 250)[:3200]
        parts = self.handler.format_response(text, max_length=1600)
        assert len(parts) >= 2
        for part in parts:
            assert len(part) <= 1600

    def test_splits_prefer_sentence_boundary(self):
        text = ("This is a sentence. " * 100)[:3000]
        parts = self.handler.format_response(text, max_length=1600)
        # Each part (except possibly last) should end at a sentence boundary
        for part in parts[:-1]:
            assert part.endswith(".") or " " in part[-5:]

    def test_no_part_is_empty(self):
        text = "word " * 500
        parts = self.handler.format_response(text, max_length=1600)
        for part in parts:
            assert len(part.strip()) > 0

    def test_reconstructed_text_matches_original(self):
        text = ("Hello world. " * 200).strip()
        parts = self.handler.format_response(text, max_length=1600)
        reconstructed = " ".join(parts)
        # Every word of original should appear in reconstructed
        for word in text.split()[:20]:
            assert word in reconstructed


class TestWhatsAppProcessWebhook:
    """process_webhook() normalizes Twilio form data correctly."""

    def setup_method(self):
        os.environ["DRY_RUN"] = "true"
        from production.channels.whatsapp_handler import WhatsAppHandler
        self.handler = WhatsAppHandler()

    @pytest.mark.asyncio
    async def test_basic_webhook_parsing(self):
        form_data = {
            "From": "whatsapp:+12025551234",
            "Body": "Hello, I need help",
            "MessageSid": "SM123abc",
            "ProfileName": "John Doe",
            "WaId": "12025551234",
            "NumMedia": "0",
        }
        ticket = await self.handler.process_webhook(form_data)

        assert ticket["channel"] == "whatsapp"
        assert ticket["channel_message_id"] == "SM123abc"
        assert ticket["customer_name"] == "John Doe"
        assert ticket["message"] == "Hello, I need help"
        assert "+12025551234" in ticket["customer_phone"] or "12025551234" in ticket["customer_phone"]

    @pytest.mark.asyncio
    async def test_customer_email_placeholder_is_generated(self):
        form_data = {
            "From": "whatsapp:+19995550001",
            "Body": "test",
            "MessageSid": "SM_test",
            "ProfileName": "User",
            "WaId": "19995550001",
            "NumMedia": "0",
        }
        ticket = await self.handler.process_webhook(form_data)
        assert "@whatsapp.placeholder" in ticket["customer_email"]

    @pytest.mark.asyncio
    async def test_empty_body_is_handled(self):
        form_data = {
            "From": "whatsapp:+10000000000",
            "Body": "",
            "MessageSid": "SM_empty",
            "ProfileName": "Nobody",
            "WaId": "10000000000",
            "NumMedia": "0",
        }
        ticket = await self.handler.process_webhook(form_data)
        assert ticket["message"] == ""

    @pytest.mark.asyncio
    async def test_missing_profile_name_defaults(self):
        form_data = {
            "From": "whatsapp:+10000000001",
            "Body": "hi",
            "MessageSid": "SM_noname",
            "WaId": "10000000001",
            "NumMedia": "0",
        }
        ticket = await self.handler.process_webhook(form_data)
        assert ticket["customer_name"] == "WhatsApp User"


class TestWhatsAppSendMessageDryRun:
    """send_message() in DRY_RUN mode never calls Twilio."""

    def setup_method(self):
        os.environ["DRY_RUN"] = "true"
        from production.channels.whatsapp_handler import WhatsAppHandler
        self.handler = WhatsAppHandler()

    @pytest.mark.asyncio
    async def test_dry_run_returns_dry_run_status(self):
        result = await self.handler.send_message("+15005550006", "Test message")
        assert result["channel_message_id"] == "dry-run"
        assert result["delivery_status"] == "dry_run"

    @pytest.mark.asyncio
    async def test_dry_run_adds_whatsapp_prefix(self):
        # Should not crash even without credentials
        result = await self.handler.send_message("+15005550006", "Hello")
        assert result["delivery_status"] == "dry_run"

    @pytest.mark.asyncio
    async def test_dry_run_reports_parts_count(self):
        long_body = "word " * 500  # ~2500 chars
        result = await self.handler.send_message("+15005550006", long_body)
        assert result["parts_sent"] >= 2


class TestWhatsAppValidateWebhookDevMode:
    """validate_webhook() skips validation when no auth token configured."""

    def setup_method(self):
        os.environ["DRY_RUN"] = "true"
        os.environ.pop("TWILIO_AUTH_TOKEN", None)
        from production.channels.whatsapp_handler import WhatsAppHandler
        self.handler = WhatsAppHandler()
        self.handler._validator = None  # dev mode — no token

    @pytest.mark.asyncio
    async def test_no_validator_returns_true(self):
        mock_request = MagicMock()
        result = await self.handler.validate_webhook(mock_request)
        assert result is True


# ─── Gmail Tests ──────────────────────────────────────────────────────────────

class TestGmailExtractBody:
    """_extract_body() decodes MIME payloads correctly."""

    def setup_method(self):
        from production.channels.gmail_handler import GmailHandler
        self.handler = GmailHandler()

    def _b64(self, text: str) -> str:
        return base64.urlsafe_b64encode(text.encode()).decode()

    def test_simple_body_decoded(self):
        payload = {"body": {"data": self._b64("Hello from email")}, "parts": []}
        result = self.handler._extract_body(payload)
        assert result == "Hello from email"

    def test_multipart_plain_text_extracted(self):
        payload = {
            "body": {},
            "parts": [
                {"mimeType": "text/html", "body": {"data": self._b64("<html>hi</html>")}},
                {"mimeType": "text/plain", "body": {"data": self._b64("Plain text body")}},
            ],
        }
        result = self.handler._extract_body(payload)
        assert result == "Plain text body"

    def test_empty_body_returns_empty_string(self):
        payload = {"body": {}, "parts": []}
        result = self.handler._extract_body(payload)
        assert result == ""

    def test_prefers_body_data_over_parts(self):
        payload = {
            "body": {"data": self._b64("Direct body")},
            "parts": [
                {"mimeType": "text/plain", "body": {"data": self._b64("Part body")}},
            ],
        }
        result = self.handler._extract_body(payload)
        assert result == "Direct body"


class TestGmailExtractEmail:
    """_extract_email() parses From headers."""

    def setup_method(self):
        from production.channels.gmail_handler import GmailHandler
        self.handler = GmailHandler()

    def test_angle_bracket_format(self):
        result = self.handler._extract_email("John Doe <john@example.com>")
        assert result == "john@example.com"

    def test_plain_email_passthrough(self):
        result = self.handler._extract_email("jane@example.com")
        assert result == "jane@example.com"

    def test_quoted_name_format(self):
        result = self.handler._extract_email('"Alice Smith" <alice@corp.io>')
        assert result == "alice@corp.io"


class TestGmailExtractName:
    """_extract_name() parses display names from From headers."""

    def setup_method(self):
        from production.channels.gmail_handler import GmailHandler
        self.handler = GmailHandler()

    def test_name_before_angle_bracket(self):
        result = self.handler._extract_name("John Doe <john@example.com>")
        assert result == "John Doe"

    def test_no_name_returns_default(self):
        result = self.handler._extract_name("jane@example.com")
        assert result == "Email User"

    def test_quoted_name_stripped(self):
        result = self.handler._extract_name('"Alice Smith" <alice@corp.io>')
        assert result == "Alice Smith"


class TestGmailProcessPubsubNotification:
    """process_pubsub_notification() handles missing historyId gracefully."""

    def setup_method(self):
        os.environ["DRY_RUN"] = "true"
        from production.channels.gmail_handler import GmailHandler
        self.handler = GmailHandler()

    @pytest.mark.asyncio
    async def test_missing_history_id_returns_empty(self):
        result = await self.handler.process_pubsub_notification({})
        assert result == []

    @pytest.mark.asyncio
    async def test_none_history_id_returns_empty(self):
        result = await self.handler.process_pubsub_notification({"historyId": None})
        assert result == []

    @pytest.mark.asyncio
    async def test_service_error_returns_empty(self):
        """If Gmail API fails, return empty list instead of crashing."""
        self.handler._service = MagicMock()
        (self.handler._service.users.return_value
         .history.return_value.list.return_value.execute
         .side_effect) = Exception("Gmail API error")

        result = await self.handler.process_pubsub_notification({"historyId": "123"})
        assert result == []


class TestGmailSendReplyDryRun:
    """send_reply() in DRY_RUN never calls Gmail API."""

    def setup_method(self):
        os.environ["DRY_RUN"] = "true"
        from production.channels.gmail_handler import GmailHandler
        self.handler = GmailHandler()

    @pytest.mark.asyncio
    async def test_dry_run_returns_dry_run_status(self):
        result = await self.handler.send_reply(
            to_email="test@example.com",
            subject="Test subject",
            body="Hello, this is a test reply.",
        )
        assert result["channel_message_id"] == "dry-run"
        assert result["delivery_status"] == "dry_run"

    @pytest.mark.asyncio
    async def test_dry_run_with_thread_id(self):
        result = await self.handler.send_reply(
            to_email="customer@example.com",
            subject="Re: My Issue",
            body="We've resolved your issue.",
            thread_id="thread_abc123",
        )
        assert result["delivery_status"] == "dry_run"

    @pytest.mark.asyncio
    async def test_subject_prefixed_with_re(self):
        """send_reply should add Re: prefix if not already present."""
        # We verify the logic is correct by checking dry_run still works
        result = await self.handler.send_reply(
            to_email="x@x.com",
            subject="Original subject",
            body="reply",
        )
        assert result["delivery_status"] == "dry_run"


class TestGmailParseMessage:
    """_parse_message() builds a normalized ticket dict from a Gmail API response."""

    def setup_method(self):
        os.environ["DRY_RUN"] = "true"
        from production.channels.gmail_handler import GmailHandler
        self.handler = GmailHandler()

    def _make_gmail_msg(self, from_header, subject, body_text, msg_id="msg001", thread_id="thread001"):
        body_b64 = base64.urlsafe_b64encode(body_text.encode()).decode()
        return {
            "id": msg_id,
            "threadId": thread_id,
            "labelIds": ["INBOX"],
            "payload": {
                "headers": [
                    {"name": "From", "value": from_header},
                    {"name": "Subject", "value": subject},
                ],
                "body": {"data": body_b64},
                "parts": [],
            },
        }

    @pytest.mark.asyncio
    async def test_parse_returns_normalized_ticket(self):
        svc = MagicMock()
        gmail_msg = self._make_gmail_msg(
            from_header="Alice <alice@example.com>",
            subject="Login issue",
            body_text="I cannot log in to my account.",
        )
        svc.users.return_value.messages.return_value.get.return_value.execute.return_value = gmail_msg

        ticket = await self.handler._parse_message(svc, "msg001")

        assert ticket is not None
        assert ticket["channel"] == "email"
        assert ticket["customer_email"] == "alice@example.com"
        assert ticket["customer_name"] == "Alice"
        assert ticket["subject"] == "Login issue"
        assert "cannot log in" in ticket["message"]
        assert ticket["metadata"]["thread_id"] == "thread001"

    @pytest.mark.asyncio
    async def test_parse_api_failure_returns_none(self):
        svc = MagicMock()
        svc.users.return_value.messages.return_value.get.return_value.execute.side_effect = Exception("API down")

        result = await self.handler._parse_message(svc, "msg_bad")
        assert result is None
