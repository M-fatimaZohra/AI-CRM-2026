"""
WhatsApp channel handler — Twilio webhook intake + outbound send.
"""

import logging
import os
import re

from fastapi import HTTPException, Request
from twilio.request_validator import RequestValidator
from twilio.rest import Client

logger = logging.getLogger(__name__)


class WhatsAppHandler:
    def __init__(self):
        self.account_sid = os.getenv("TWILIO_ACCOUNT_SID", "")
        self.auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
        self.from_number = os.getenv("TWILIO_WHATSAPP_NUMBER", "whatsapp:+14155238886")
        self._client: Client | None = None
        self._validator = RequestValidator(self.auth_token) if self.auth_token else None

    @property
    def client(self) -> Client:
        if self._client is None:
            self._client = Client(self.account_sid, self.auth_token)
        return self._client

    async def validate_webhook(self, request: Request) -> bool:
        if not self._validator:
            return True  # DRY_RUN / dev mode — skip validation
        signature = request.headers.get("X-Twilio-Signature", "")
        url = str(request.url)
        form = await request.form()
        return self._validator.validate(url, dict(form), signature)

    async def process_webhook(self, form_data: dict) -> dict:
        """Normalize Twilio WhatsApp webhook payload into a unified ticket dict."""
        raw_from = form_data.get("From", "")
        phone = raw_from.replace("whatsapp:", "").strip()
        # Look up real email via customer_identifiers (set when web form was submitted with phone)
        try:
            from production.database import queries
            real_email = await queries.get_email_by_phone(phone)
        except Exception:
            real_email = None
        customer_email = real_email or f"{re.sub(r'[^0-9]', '', phone)}@whatsapp.placeholder"

        return {
            "channel": "whatsapp",
            "channel_message_id": form_data.get("MessageSid", ""),
            "customer_email": customer_email,
            "customer_name": form_data.get("ProfileName", "WhatsApp User"),
            "customer_phone": phone,
            "subject": "WhatsApp message",
            "message": form_data.get("Body", ""),
            "metadata": {
                "wa_id": form_data.get("WaId", ""),
                "num_media": form_data.get("NumMedia", "0"),
            },
        }

    def format_response(self, response: str, max_length: int = 1600) -> list[str]:
        """Split a long response into WhatsApp-sized chunks (max 1600 chars per message)."""
        if len(response) <= max_length:
            return [response]

        parts = []
        remaining = response
        while remaining:
            if len(remaining) <= max_length:
                parts.append(remaining)
                break
            # Prefer splitting on sentence boundary, then word boundary
            cut = remaining.rfind(". ", 0, max_length)
            if cut == -1:
                cut = remaining.rfind(" ", 0, max_length)
            if cut == -1:
                cut = max_length
            else:
                cut += 1  # include the period/space in this chunk
            parts.append(remaining[:cut].strip())
            remaining = remaining[cut:].strip()
        return parts

    async def send_message(self, to_phone: str, body: str) -> dict:
        """Send WhatsApp reply via Twilio. Splits messages >1600 chars automatically."""
        if not to_phone.startswith("whatsapp:"):
            to_phone = f"whatsapp:{to_phone}"

        parts = self.format_response(body)

        if os.getenv("DRY_RUN", "true").lower() == "true":
            for i, part in enumerate(parts):
                logger.info("[DRY RUN] WhatsApp send to=%s part=%d/%d body=%s",
                            to_phone, i + 1, len(parts), part[:80])
            return {"channel_message_id": "dry-run", "delivery_status": "dry_run",
                    "parts_sent": len(parts)}

        ngrok_url = os.getenv("NGROK_URL", "")
        status_cb = f"{ngrok_url}/webhooks/whatsapp/status" if ngrok_url else None

        results = []
        for part in parts:
            kwargs = dict(body=part, from_=self.from_number, to=to_phone)
            if status_cb:
                kwargs["status_callback"] = status_cb
            msg = self.client.messages.create(**kwargs)
            results.append(msg.sid)
        return {"channel_message_id": results[0], "delivery_status": "sent",
                "parts_sent": len(results), "all_sids": results}


whatsapp_handler = WhatsAppHandler()
