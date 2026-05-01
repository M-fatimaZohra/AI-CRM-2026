"""
Gmail channel handler — polling-based inbox check + Gmail API send_reply.
Also supports Pub/Sub push webhook for production (Kubernetes).

CLI usage (run from project root):
    --auth-only    Run OAuth flow -> saves .secrets/gmail_token.json
    --test         Verify token is valid and Gmail API is reachable
    --setup-watch  Register Gmail push notifications to Pub/Sub topic (production only)
"""

import asyncio
import base64
import json
import logging
import os
import re
import secrets
import sys
import urllib.parse
from email.mime.text import MIMEText
from http.server import BaseHTTPRequestHandler, HTTPServer

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/gmail.modify",  # read + mark-as-read + send
]

POLL_INTERVAL_SECONDS = 300  # 5 min — real-time delivery via Pub/Sub push; poller is backup only

# Gmail label IDs that indicate automated/non-human mail — skip these entirely
_SKIP_LABELS = {"CATEGORY_PROMOTIONS", "CATEGORY_SOCIAL", "CATEGORY_UPDATES", "CATEGORY_FORUMS", "SPAM"}

# Sender patterns that are automated — never reply to these
_AUTOMATED_SENDER_PATTERNS = [
    "no-reply", "noreply", "do-not-reply", "donotreply",
    "notifications@", "notification@", "alert@", "alerts@",
    "mailer@", "mailer-daemon", "postmaster@", "bounce@",
    "support@email.", "no_reply",
]

# Keywords that confirm this email is about PingNest support
_PINGNEST_KEYWORDS = {
    "pingnest", "ping nest", "account", "subscription", "billing", "invoice",
    "payment", "refund", "plan", "upgrade", "downgrade", "cancel", "feature",
    "integration", "api", "webhook", "channel", "whatsapp", "support",
    "bug", "error", "issue", "problem", "help", "question", "reset", "password",
    "login", "dashboard", "notification", "report", "analytics",
}


def _is_automated_sender(email: str) -> bool:
    email_lower = email.lower()
    return any(pattern in email_lower for pattern in _AUTOMATED_SENDER_PATTERNS)


def _is_pingnest_related(subject: str, body: str) -> bool:
    text = (subject + " " + body).lower()
    return any(kw in text for kw in _PINGNEST_KEYWORDS)


class GmailHandler:
    def __init__(self):
        self._service = None

    def _get_service(self):
        if self._service is None:
            creds_path = os.getenv("GMAIL_TOKEN_PATH", ".secrets/gmail_token.json")
            if not os.path.exists(creds_path):
                raise FileNotFoundError(f"Gmail token not found: {creds_path}")
            creds = Credentials.from_authorized_user_file(creds_path, SCOPES)
            self._service = build("gmail", "v1", credentials=creds)
        return self._service

    async def process_pubsub_notification(self, pubsub_data: dict) -> list[dict]:
        """
        Process a Gmail Pub/Sub push notification.
        Returns list of normalized ticket dicts for new messages.
        """
        history_id = pubsub_data.get("historyId")
        if not history_id:
            return []

        svc = self._get_service()
        try:
            history = svc.users().history().list(
                userId="me",
                startHistoryId=history_id,
                historyTypes=["messageAdded"],
            ).execute()
        except Exception as e:
            logger.error("Gmail history.list failed: %s", e)
            # Dev mode: Locust sends fake historyIds — synthesize ticket from payload data
            if os.getenv("ENVIRONMENT") == "development" and pubsub_data.get("emailAddress"):
                logger.info("Gmail dev-mode synthetic ticket for %s", pubsub_data["emailAddress"])
                return [self._make_synthetic_ticket(pubsub_data)]
            return []

        tickets = []
        for record in history.get("history", []):
            for msg_added in record.get("messagesAdded", []):
                msg_id = msg_added["message"]["id"]
                ticket = await self._parse_message(svc, msg_id)
                if ticket:
                    tickets.append(ticket)
        return tickets

    def _make_synthetic_ticket(self, pubsub_data: dict) -> dict:
        from datetime import datetime, timezone
        email = pubsub_data.get("emailAddress", "unknown@example.com")
        return {
            "channel": "email",
            "channel_message_id": f"synthetic_{pubsub_data.get('historyId', 'unknown')}",
            "customer_email": email,
            "customer_name": email.split("@")[0],
            "subject": pubsub_data.get("subject", "Support Request"),
            "body": pubsub_data.get("body", "Customer support request"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    async def _parse_message(self, svc, message_id: str) -> dict | None:
        try:
            msg = svc.users().messages().get(
                userId="me", id=message_id, format="full"
            ).execute()
        except Exception as e:
            logger.error("Gmail messages.get failed id=%s: %s", message_id, e)
            return None

        headers = {h["name"]: h["value"] for h in msg["payload"].get("headers", [])}
        body = self._extract_body(msg["payload"])
        from_header = headers.get("From", "")

        return {
            "channel": "email",
            "channel_message_id": message_id,
            "customer_email": self._extract_email(from_header),
            "customer_name": self._extract_name(from_header),
            "subject": headers.get("Subject", "(no subject)"),
            "message": body,
            "metadata": {
                "thread_id": msg.get("threadId"),
                "label_ids": msg.get("labelIds", []),
            },
        }

    def _extract_body(self, payload: dict) -> str:
        if payload.get("body", {}).get("data"):
            return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8")
        for part in payload.get("parts", []):
            if part.get("mimeType") == "text/plain":
                data = part.get("body", {}).get("data", "")
                if data:
                    return base64.urlsafe_b64decode(data).decode("utf-8")
        return ""

    def _extract_email(self, from_header: str) -> str:
        match = re.search(r"<(.+?)>", from_header)
        return match.group(1) if match else from_header.strip()

    def _extract_name(self, from_header: str) -> str:
        match = re.match(r'^"?([^"<]+)"?\s*<', from_header)
        return match.group(1).strip() if match else "Email User"

    async def send_reply(
        self, to_email: str, subject: str, body: str, thread_id: str | None = None
    ) -> dict:
        if os.getenv("DRY_RUN", "true").lower() == "true":
            logger.info("[DRY RUN] Gmail send to=%s subject=%s", to_email, subject[:60])
            return {"channel_message_id": "dry-run", "delivery_status": "dry_run"}

        svc = self._get_service()
        message = MIMEText(body)
        message["to"] = to_email
        message["subject"] = subject if subject.startswith("Re:") else f"Re: {subject}"

        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("utf-8")
        send_body: dict = {"raw": raw}
        if thread_id:
            send_body["threadId"] = thread_id

        result = svc.users().messages().send(userId="me", body=send_body).execute()
        return {"channel_message_id": result["id"], "delivery_status": "sent"}

    async def poll_inbox(self, after_epoch: int = 0) -> list[dict]:
        """
        Poll Gmail INBOX for unread human messages received after after_epoch.
        Skips: promotions, social, automated senders, agent's own emails.
        Marks each processed message as read regardless of whether it's PingNest-related.
        Returns only PingNest-related tickets for the agent to handle.
        """
        svc = self._get_service()
        agent_email = os.getenv("GMAIL_ADDRESS", "fatimaassistantcherry@gmail.com").lower()

        # Build query: unread, in inbox, received after server start
        query = "is:unread in:inbox"
        if after_epoch:
            query += f" after:{after_epoch}"

        try:
            result = svc.users().messages().list(
                userId="me",
                q=query,
                maxResults=20,
            ).execute()
        except Exception as e:
            logger.error("Gmail poll failed: %s", e)
            return []

        tickets = []
        for msg_ref in result.get("messages", []):
            msg_id = msg_ref["id"]

            # Fetch minimal metadata first to check labels cheaply
            try:
                meta = svc.users().messages().get(
                    userId="me", id=msg_id, format="metadata",
                    metadataHeaders=["From", "Subject"],
                ).execute()
            except Exception as e:
                logger.warning("Gmail metadata fetch failed id=%s: %s", msg_id, e)
                continue

            label_ids = set(meta.get("labelIds", []))

            # Skip promotional, social, spam categories
            if label_ids & _SKIP_LABELS:
                logger.debug("Gmail: skipping category email id=%s labels=%s", msg_id, label_ids)
                self._mark_read(svc, msg_id)
                continue

            headers = {h["name"]: h["value"] for h in meta.get("payload", {}).get("headers", [])}
            from_header = headers.get("From", "")
            sender_email = self._extract_email(from_header)

            # Skip agent's own emails (reply loop protection)
            if sender_email.lower() == agent_email:
                self._mark_read(svc, msg_id)
                continue

            # Skip automated senders (no-reply, notifications, etc.)
            if _is_automated_sender(sender_email):
                logger.info("Gmail: skipping automated sender=%s", sender_email)
                self._mark_read(svc, msg_id)
                continue

            # Now fetch full message body for relevance check
            ticket = await self._parse_message(svc, msg_id)
            if not ticket:
                continue

            # Mark as read regardless — we've seen it
            self._mark_read(svc, msg_id)

            # Only pass PingNest-related emails to the agent
            if not _is_pingnest_related(ticket.get("subject", ""), ticket.get("message", "")):
                logger.info("Gmail: skipping non-PingNest email from=%s subject=%r", sender_email, ticket.get("subject"))
                continue

            tickets.append(ticket)

        return tickets

    def _mark_read(self, svc, msg_id: str) -> None:
        try:
            svc.users().messages().modify(
                userId="me", id=msg_id,
                body={"removeLabelIds": ["UNREAD"]},
            ).execute()
        except Exception as e:
            logger.warning("Failed to mark message read id=%s: %s", msg_id, e)

    async def setup_push_notifications(self, topic_name: str) -> dict:
        svc = self._get_service()
        return svc.users().watch(
            userId="me",
            body={"labelIds": ["INBOX"], "topicName": topic_name, "labelFilterAction": "include"},
        ).execute()


gmail_handler = GmailHandler()


async def run_gmail_poller(kafka_producer=None):
    """
    Long-running polling loop. Only processes emails received AFTER server starts.
    Skips promotions, social, automated senders, and non-PingNest emails.
    """
    import time
    from production.agent.customer_success_agent import handle_ticket

    # Only process emails arriving after this server started
    startup_epoch = int(time.time())
    logger.info("Gmail poller started (interval=%ds, ignoring emails before epoch=%d)", POLL_INTERVAL_SECONDS, startup_epoch)

    while True:
        await asyncio.sleep(POLL_INTERVAL_SECONDS)
        try:
            tickets = await gmail_handler.poll_inbox(after_epoch=startup_epoch)
            if tickets:
                logger.info("Gmail poller: %d PingNest email(s) to process", len(tickets))
            for ticket in tickets:
                try:
                    result = await handle_ticket(ticket)
                    logger.info(
                        "Gmail ticket processed status=%s email=%s",
                        result.get("status"),
                        ticket.get("customer_email"),
                    )
                    if kafka_producer:
                        try:
                            from production.kafka_client import TOPIC_INCOMING
                            await kafka_producer.send(TOPIC_INCOMING, {**ticket, "status": result.get("status", "processed")})
                        except Exception as e:
                            logger.warning("Kafka audit for Gmail ticket failed: %s", e)
                except Exception as e:
                    logger.error("Gmail ticket processing failed: %s", e)
        except Exception as e:
            logger.error("Gmail poller cycle error: %s", e)


if __name__ == "__main__":
    import asyncio
    from dotenv import load_dotenv
    load_dotenv()

    def _cmd_auth():
        import webbrowser
        import requests
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

        creds_path = os.getenv("GMAIL_CREDENTIALS_PATH", ".secrets/gmail_credentials.json")
        token_path = os.getenv("GMAIL_TOKEN_PATH", ".secrets/gmail_token.json")

        if not os.path.exists(creds_path):
            print(f"ERROR: credentials not found: {creds_path}")
            sys.exit(1)

        with open(creds_path) as f:
            raw = json.load(f)
        info = raw.get("installed") or raw.get("web") or {}
        client_id = info["client_id"]
        client_secret = info["client_secret"]
        redirect_uri = "http://localhost:9999/callback"

        state = secrets.token_urlsafe(16)
        auth_url = (
            "https://accounts.google.com/o/oauth2/auth"
            f"?response_type=code"
            f"&client_id={urllib.parse.quote(client_id)}"
            f"&redirect_uri={urllib.parse.quote(redirect_uri)}"
            f"&scope={urllib.parse.quote(' '.join(SCOPES))}"
            f"&state={state}"
            f"&access_type=offline"
            f"&prompt=consent"
        )

        auth_code_holder = []

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                params = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                if "code" in params:
                    auth_code_holder.append(params["code"][0])
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"<h2>Authorization successful! You can close this tab.</h2>")
                else:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b"Error - no code received.")
            def log_message(self, *args):
                pass

        print("Opening browser for Google OAuth...")
        print(f"Log in with: fatimaassistantcherry@gmail.com")
        webbrowser.open(auth_url)

        server = HTTPServer(("localhost", 9999), _Handler)
        server.handle_request()

        if not auth_code_holder:
            print("ERROR: No authorization code received.")
            sys.exit(1)

        print("Exchanging code for token...")
        resp = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": auth_code_holder[0],
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            verify=False,  # Windows SSL workaround for local OAuth only
        )

        if resp.status_code != 200:
            print(f"ERROR exchanging token: {resp.text}")
            sys.exit(1)

        data = resp.json()
        token_data = {
            "token": data["access_token"],
            "refresh_token": data.get("refresh_token", ""),
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": client_id,
            "client_secret": client_secret,
            "scopes": SCOPES,
        }
        with open(token_path, "w") as f:
            json.dump(token_data, f, indent=2)

        print(f"[OK] Token saved -> {token_path}")
        print(f"     Scopes: {SCOPES}")
        print("     Run --test to verify.")

    def _cmd_test():
        token_path = os.getenv("GMAIL_TOKEN_PATH", ".secrets/gmail_token.json")
        if not os.path.exists(token_path):
            print(f"ERROR: token not found: {token_path}  ->  run --auth-only first")
            sys.exit(1)

        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
        svc = build("gmail", "v1", credentials=creds)
        profile = svc.users().getProfile(userId="me").execute()
        print(f"[OK] Connected as: {profile['emailAddress']}")
        print(f"     Messages total : {profile.get('messagesTotal', 'n/a')}")
        print(f"     Threads total  : {profile.get('threadsTotal', 'n/a')}")
        print("     Gmail API is working correctly.")

    async def _cmd_watch():
        token_path = os.getenv("GMAIL_TOKEN_PATH", ".secrets/gmail_token.json")
        topic = os.getenv("GMAIL_PUBSUB_TOPIC", "")
        if not topic:
            print("ERROR: GMAIL_PUBSUB_TOPIC not set in .env")
            sys.exit(1)
        if not os.path.exists(token_path):
            print(f"ERROR: token not found: {token_path}  ->  run --auth-only first")
            sys.exit(1)

        handler = GmailHandler()
        result = await handler.setup_push_notifications(topic)
        print(f"[OK] Gmail watch registered")
        print(f"     History ID : {result.get('historyId')}")
        print(f"     Expiration : {result.get('expiration')} ms (renew every 7 days)")
        print(f"     Topic      : {topic}")
        print()
        print("Next: point your Pub/Sub subscription push URL to your ngrok URL:")
        print("  https://<your-ngrok-id>.ngrok-free.app/webhooks/gmail")

    if "--auth-only" in sys.argv:
        _cmd_auth()
    elif "--test" in sys.argv:
        _cmd_test()
    elif "--setup-watch" in sys.argv:
        asyncio.run(_cmd_watch())
    else:
        print("Gmail handler CLI")
        print()
        print("  uv run python -m production.channels.gmail_handler --auth-only")
        print("      Run OAuth flow -> saves .secrets/gmail_token.json")
        print()
        print("  uv run python -m production.channels.gmail_handler --test")
        print("      Verify token and Gmail API connection")
        print()
        print("  uv run python -m production.channels.gmail_handler --setup-watch")
        print("      Register Gmail push notifications to Pub/Sub topic")
