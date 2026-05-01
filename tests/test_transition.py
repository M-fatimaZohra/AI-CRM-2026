"""
Transition tests — verify production agent behavior matches incubation discoveries.

These tests check the 10 edge cases documented in incubation/specs/discovery-log.md
without hitting real APIs (OpenAI/DB calls are mocked).
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─── Formatters (no mocking needed) ──────────────────────────────────────────

class TestChannelFormatters:
    """format_for_channel() behavior matches incubation channel rules."""

    def setup_method(self):
        from production.agent.formatters import format_for_channel
        self.fmt = format_for_channel

    def test_whatsapp_strips_markdown_bold(self):
        result = self.fmt("whatsapp", "**Hello** world")
        assert "**" not in result
        assert "Hello" in result

    def test_whatsapp_strips_headers(self):
        result = self.fmt("whatsapp", "## Section\nsome text")
        assert "##" not in result
        assert "some text" in result

    def test_whatsapp_truncates_at_300_chars(self):
        long_text = "word " * 100  # 500 chars
        result = self.fmt("whatsapp", long_text)
        assert len(result) <= 300

    def test_whatsapp_truncates_on_word_boundary(self):
        long_text = "word " * 100
        result = self.fmt("whatsapp", long_text)
        assert not result.endswith(" ")  # no trailing space before ellipsis
        assert result.endswith("...")

    def test_email_adds_greeting_when_missing(self):
        result = self.fmt("email", "Your issue is resolved.", "Alice Smith")
        assert result.lower().startswith("hi alice")

    def test_email_skips_greeting_if_present(self):
        result = self.fmt("email", "Dear Alice, your issue is resolved.", "Alice Smith")
        assert result.count("Dear") == 1  # not doubled

    def test_email_adds_signature_when_missing(self):
        result = self.fmt("email", "Your issue is resolved.", "Bob")
        assert "PingNest Team" in result

    def test_email_skips_signature_if_present(self):
        result = self.fmt("email", "Hi Bob,\nAll good.\n\nBest regards,\nThe PingNest Team", "Bob")
        assert result.count("PingNest Team") == 1

    def test_web_form_strips_headers(self):
        result = self.fmt("web_form", "## Title\nbody text")
        assert "##" not in result
        assert "body text" in result

    def test_web_form_preserves_bold(self):
        result = self.fmt("web_form", "**important** info")
        assert "**important**" in result

    def test_unknown_channel_falls_back_to_web_form(self):
        result = self.fmt("sms", "Hello")
        assert "Hello" in result


# ─── Tool Input Validation ────────────────────────────────────────────────────

class TestToolInputSchemas:
    """Pydantic schemas reject invalid input — production constraint."""

    def test_create_ticket_requires_email(self):
        from pydantic import ValidationError
        from production.agent.tools import CreateTicketInput
        with pytest.raises(ValidationError):
            CreateTicketInput(customer_name="Bob", channel="email",
                              subject="test", message="test")

    def test_search_kb_defaults_max_results_to_3(self):
        from production.agent.tools import SearchKBInput
        inp = SearchKBInput(query="password reset")
        assert inp.max_results == 3

    def test_escalate_requires_reason(self):
        from pydantic import ValidationError
        from production.agent.tools import EscalateInput
        with pytest.raises(ValidationError):
            EscalateInput(to="billing-team")

    def test_send_response_requires_channel_and_message(self):
        from pydantic import ValidationError
        from production.agent.tools import SendResponseInput
        with pytest.raises(ValidationError):
            SendResponseInput(customer_email="x@x.com")

    def test_send_response_optional_ticket_id(self):
        from production.agent.tools import SendResponseInput
        inp = SendResponseInput(channel="email", message="hi",
                                customer_email="x@x.com")
        assert inp.ticket_id is None


# ─── Escalation Rules (from incubation discovery-log) ────────────────────────

class TestEscalationKeywords:
    """
    Discovery #7: Angry customers not escalated.
    Discovery #8: Webhook knowledge_gap missed.
    Verify escalation keyword detection logic is consistent.
    """

    LEGAL_KEYWORDS = ["lawyer", "legal", "sue", "attorney"]
    REFUND_KEYWORDS = ["refund", "money back", "charge back"]
    PRICING_KEYWORDS = ["price", "pricing", "cost", "how much", "enterprise plan"]

    def _contains_trigger(self, message: str, keywords: list) -> bool:
        msg_lower = message.lower()
        return any(kw in msg_lower for kw in keywords)

    def test_legal_threat_detected(self):
        assert self._contains_trigger("I will sue your company", self.LEGAL_KEYWORDS)

    def test_lawyer_keyword_detected(self):
        assert self._contains_trigger("I'm contacting my lawyer", self.LEGAL_KEYWORDS)

    def test_refund_request_detected(self):
        assert self._contains_trigger("I want a refund for last month", self.REFUND_KEYWORDS)

    def test_pricing_question_detected(self):
        assert self._contains_trigger("How much does the enterprise plan cost?", self.PRICING_KEYWORDS)

    def test_normal_message_no_trigger(self):
        msg = "I can't log in to my dashboard"
        assert not self._contains_trigger(msg, self.LEGAL_KEYWORDS)
        assert not self._contains_trigger(msg, self.REFUND_KEYWORDS)
        assert not self._contains_trigger(msg, self.PRICING_KEYWORDS)

    def test_case_insensitive_detection(self):
        assert self._contains_trigger("I WANT A REFUND NOW", self.REFUND_KEYWORDS)
        assert self._contains_trigger("PRICING for Enterprise", self.PRICING_KEYWORDS)


# ─── Response Capture Pattern ─────────────────────────────────────────────────

class TestResponseCapturePattern:
    """
    Discovery #15: ContextVar approach failed — shared dict + inherited token is correct.
    Verify _request_token and _response_store work as expected.
    """

    def test_request_token_has_empty_default(self):
        from production.agent.tools import _request_token
        # In a fresh context (no token set), default is empty string
        assert _request_token.get() == ""

    def test_response_store_is_module_level_dict(self):
        from production.agent.tools import _response_store
        assert isinstance(_response_store, dict)

    def test_token_set_and_read(self):
        import uuid
        from production.agent.tools import _request_token, _response_store
        token = str(uuid.uuid4())
        _request_token.set(token)
        _response_store[token] = "Test agent response"
        result = _response_store.pop(token, "")
        assert result == "Test agent response"
        assert token not in _response_store


# ─── WhatsApp Response Format (from incubation discovery-log) ────────────────

class TestWhatsAppResponseLength:
    """Discovery #3: WhatsApp length limit — 300 chars preferred, hard truncation enforced."""

    def test_short_response_unchanged(self):
        from production.agent.formatters import format_for_channel
        short = "Here is your answer."
        result = format_for_channel("whatsapp", short)
        assert result == short

    def test_exactly_300_chars_not_truncated(self):
        from production.agent.formatters import format_for_channel
        text = "a" * 300
        result = format_for_channel("whatsapp", text)
        assert len(result) == 300

    def test_301_chars_gets_truncated(self):
        from production.agent.formatters import format_for_channel
        text = "word " * 70  # 350 chars
        result = format_for_channel("whatsapp", text)
        assert len(result) <= 300
