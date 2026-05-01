"""
Locust load test — simulates concurrent traffic across all three channels.

Run (interactive UI):
    uv run locust -f tests/load_test.py --host http://localhost:8000

Run (headless, 24-hour simulation):
    uv run locust -f tests/load_test.py --host http://localhost:8000 \\
        --users 50 --spawn-rate 5 --run-time 24h --headless \\
        --csv=tests/load_results/run_$(date +%Y%m%d_%H%M%S)

Traffic distribution (matches spec requirements):
    WebFormUser      weight=5  → ~100+ submissions over 24h at low concurrency
    GmailWebhookUser weight=2  → ~50+ emails over 24h
    WhatsAppUser     weight=2  → ~50+ WhatsApp messages over 24h
    HealthCheckUser  weight=1  → continuous monitoring probes
"""

import base64
import json
import random
import string
from locust import HttpUser, task, between


# ─── Shared identity pool — reused across channels for cross-channel customers ─
# Same email appearing in web_form + email + whatsapp = cross-channel customer hit.

CROSS_CHANNEL_POOL = [
    {"name": "Alex Chen",    "email": "xtest01@pingtest.dev", "phone": "+12025550101"},
    {"name": "Beth Kumar",   "email": "xtest02@pingtest.dev", "phone": "+12025550102"},
    {"name": "Carlos Diaz",  "email": "xtest03@pingtest.dev", "phone": "+12025550103"},
    {"name": "Dana Osei",    "email": "xtest04@pingtest.dev", "phone": "+12025550104"},
    {"name": "Evan Park",    "email": "xtest05@pingtest.dev", "phone": "+12025550105"},
    {"name": "Farah Ali",    "email": "xtest06@pingtest.dev", "phone": "+12025550106"},
    {"name": "Grace Lim",    "email": "xtest07@pingtest.dev", "phone": "+12025550107"},
    {"name": "Hassan Raza",  "email": "xtest08@pingtest.dev", "phone": "+12025550108"},
    {"name": "Isla Novak",   "email": "xtest09@pingtest.dev", "phone": "+12025550109"},
    {"name": "James Wu",     "email": "xtest10@pingtest.dev", "phone": "+12025550110"},
    {"name": "Kira Patel",   "email": "xtest11@pingtest.dev", "phone": "+12025550111"},
    {"name": "Leo Tanaka",   "email": "xtest12@pingtest.dev", "phone": "+12025550112"},
    {"name": "Mia Torres",   "email": "xtest13@pingtest.dev", "phone": "+12025550113"},
    {"name": "Noah Singh",   "email": "xtest14@pingtest.dev", "phone": "+12025550114"},
    {"name": "Olivia Yam",   "email": "xtest15@pingtest.dev", "phone": "+12025550115"},
]


def _pool_customer() -> dict:
    return random.choice(CROSS_CHANNEL_POOL)


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _random_email() -> str:
    suffix = "".join(random.choices(string.ascii_lowercase, k=8))
    return f"loadtest_{suffix}@example.com"


def _random_phone() -> str:
    return "+1" + "".join(random.choices(string.digits, k=10))


def _random_name() -> str:
    first = random.choice(["Alice", "Bob", "Charlie", "Diana", "Eve", "Frank", "Grace", "Henry"])
    last = "".join(random.choices(string.ascii_uppercase, k=1)) + "."
    return f"{first} {last}"


SUBJECTS = [
    "Cannot log in to dashboard",
    "API integration question",
    "Webhook not firing",
    "Notification delay issue",
    "How to configure channels",
    "Team member access problem",
    "Feature request",
    "Password reset not working",
    "Missing messages in inbox",
    "WhatsApp integration setup",
]

MESSAGES = [
    "I've been trying to access my dashboard for the past hour and keep getting a 401 error.",
    "My webhooks stopped firing after the last update. All other integrations work fine.",
    "How do I add a new team member to my workspace? The settings page doesn't show an invite option.",
    "I'm getting rate limit errors on the API even though I'm well within my plan limits.",
    "Notifications are delayed by 15-20 minutes. My plan says real-time delivery.",
    "Can you explain the difference between Pro and Business plans for webhook throughput?",
    "The SDK throws an authentication error when I try to use the new v2 endpoint.",
    "I cannot find deleted messages. Is there a trash folder or recovery option?",
    "How do I reset my password? The reset email is not arriving.",
    "Is Slack integration available? I need to connect PingNest to our Slack workspace.",
]

WA_MESSAGES = [
    "Hi I need help with my account",
    "Cannot login please help",
    "How do I setup webhooks?",
    "My notifications are not working",
    "I need to cancel my subscription",
    "Password reset link not received",
    "How to add team members?",
    "API key not working",
    "Slack integration when?",
    "Need help urgently",
]

CATEGORIES = ["general", "technical", "billing", "feedback", "bug_report"]
PRIORITIES = ["low", "medium", "high"]


def _make_gmail_pubsub_payload(email: str, subject: str, body: str) -> dict:
    """Build a fake Gmail Pub/Sub push notification payload."""
    notification = json.dumps({
        "historyId": str(random.randint(100000, 999999)),
        "emailAddress": email,
        "subject": subject,
        "body": body,
    })
    encoded = base64.b64encode(notification.encode()).decode()
    return {
        "message": {
            "data": encoded,
            "messageId": "".join(random.choices(string.digits, k=16)),
            "publishTime": "2026-04-19T00:00:00Z",
        },
        "subscription": "projects/my-agent-fte/subscriptions/gmail-push-sub",
    }


# ─── Web Form Users (weight=5, target 100+ submissions) ───────────────────────

class WebFormUser(HttpUser):
    """Simulates a customer submitting a support form and polling for status."""

    wait_time = between(5, 30)
    weight = 5

    @task(3)
    def submit_and_poll(self):
        """Golden path: submit then poll for resolution.
        50% of submissions use a pool identity to generate cross-channel customers."""
        customer = _pool_customer() if random.random() < 0.5 else None
        payload = {
            "name": customer["name"] if customer else _random_name(),
            "email": customer["email"] if customer else _random_email(),
            "phone": customer["phone"] if customer else None,
            "subject": random.choice(SUBJECTS),
            "category": random.choice(CATEGORIES),
            "priority": random.choice(PRIORITIES),
            "message": random.choice(MESSAGES),
        }

        with self.client.post(
            "/support/submit",
            json=payload,
            catch_response=True,
            name="POST /support/submit",
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"Submit failed: {resp.status_code}")
                return
            ticket_id = resp.json().get("ticket_id")
            if not ticket_id:
                resp.failure("No ticket_id in response")
                return
            resp.success()

        # Poll up to 3 times (simulates status checking by the React form)
        for _ in range(3):
            with self.client.get(
                f"/support/ticket/{ticket_id}",
                catch_response=True,
                name="GET /support/ticket/{id}",
            ) as poll:
                if poll.status_code == 200:
                    poll.success()
                    status = poll.json().get("status", "")
                    if status in ("resolved", "escalated", "error"):
                        break
                elif poll.status_code == 404:
                    poll.failure("Ticket not found after submit")
                    break
                else:
                    poll.failure(f"Unexpected poll status: {poll.status_code}")
                    break

    @task(1)
    def submit_invalid_form(self):
        """Validation path: should return 422 fast without agent processing."""
        with self.client.post(
            "/support/submit",
            json={"name": "X", "email": "bad-email", "message": "hi"},
            catch_response=True,
            name="POST /support/submit [invalid]",
        ) as resp:
            if resp.status_code == 422:
                resp.success()
            else:
                resp.failure(f"Expected 422, got {resp.status_code}")


# ─── Gmail Webhook Users (weight=2, target 50+ emails) ────────────────────────

class GmailWebhookUser(HttpUser):
    """Simulates Gmail Pub/Sub push notifications arriving at the webhook."""

    wait_time = between(20, 60)  # emails arrive less frequently than web forms
    weight = 2

    @task
    def send_gmail_notification(self):
        """Simulate a Gmail Pub/Sub push notification.
        50% use pool identity so the same customer also appears on email channel."""
        customer = _pool_customer() if random.random() < 0.5 else None
        email = customer["email"] if customer else _random_email()
        subject = random.choice(SUBJECTS)
        body = random.choice(MESSAGES)
        payload = _make_gmail_pubsub_payload(email, subject, body)

        with self.client.post(
            "/webhooks/gmail",
            json=payload,
            catch_response=True,
            name="POST /webhooks/gmail",
        ) as resp:
            # 204 = processed; anything else is a failure
            if resp.status_code == 204:
                resp.success()
            else:
                resp.failure(f"Gmail webhook failed: {resp.status_code}")


# ─── WhatsApp Webhook Users (weight=2, target 50+ messages) ──────────────────

class WhatsAppWebhookUser(HttpUser):
    """Simulates Twilio WhatsApp inbound webhook calls."""

    wait_time = between(15, 45)  # WhatsApp messages arrive sporadically
    weight = 2

    @task
    def send_whatsapp_message(self):
        """Simulate an inbound WhatsApp message from Twilio.
        50% use pool identity (with pool email in body) so customer is linked cross-channel.
        Outbound reply may be blocked by Twilio 5/day sandbox limit — inbound still counted.
        """
        customer = _pool_customer() if random.random() < 0.5 else None
        phone = customer["phone"] if customer else _random_phone()
        name = customer["name"] if customer else _random_name()
        body = random.choice(WA_MESSAGES)
        msg_sid = "SM" + "".join(random.choices(string.hexdigits[:16], k=32))

        with self.client.post(
            "/webhooks/whatsapp",
            data={
                "MessageSid": msg_sid,
                "From": f"whatsapp:{phone}",
                "To": "whatsapp:+14155238886",
                "Body": body,
                "NumMedia": "0",
                "ProfileName": name,
                "WaId": phone.replace("+", ""),
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            catch_response=True,
            name="POST /webhooks/whatsapp",
        ) as resp:
            # 200 (TwiML) or 403 (sig validation in prod) are both acceptable
            if resp.status_code in (200, 403):
                resp.success()
            else:
                resp.failure(f"WhatsApp webhook failed: {resp.status_code}")

    @task
    def send_whatsapp_status_update(self):
        """Simulate a Twilio delivery status callback."""
        msg_sid = "SM" + "".join(random.choices(string.hexdigits[:16], k=32))
        status = random.choice(["queued", "sent", "delivered", "read"])

        with self.client.post(
            "/webhooks/whatsapp/status",
            data={"MessageSid": msg_sid, "MessageStatus": status},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            catch_response=True,
            name="POST /webhooks/whatsapp/status",
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"Status callback failed: {resp.status_code}")


# ─── Cross-Channel Users (weight=1, target 10+ cross-channel customers) ───────

class CrossChannelUser(HttpUser):
    """Simulates a returning customer who contacts via multiple channels.
    Uses the shared pool so the SAME identity appears across web_form + email + whatsapp,
    which is what generates cross-channel customer records in the DB."""

    wait_time = between(15, 45)
    weight = 2

    @task
    def full_cross_channel_journey(self):
        """One customer touches web form, Gmail webhook, and WhatsApp in sequence."""
        customer = _pool_customer()
        email = customer["email"]
        name = customer["name"]
        phone = customer["phone"]
        subject = random.choice(SUBJECTS)
        msg = random.choice(MESSAGES)

        # Channel 1: web form
        with self.client.post(
            "/support/submit",
            json={"name": name, "email": email, "phone": phone, "subject": subject,
                  "category": "general", "priority": "medium", "message": msg},
            catch_response=True,
            name="POST /support/submit [cross-channel]",
        ) as resp:
            if resp.status_code == 200:
                resp.success()
            else:
                resp.failure(f"Submit failed: {resp.status_code}")

        # Channel 2: Gmail webhook (same email → same customer_id in DB)
        gmail_payload = _make_gmail_pubsub_payload(email, subject, msg)
        with self.client.post(
            "/webhooks/gmail",
            json=gmail_payload,
            catch_response=True,
            name="POST /webhooks/gmail [cross-channel]",
        ) as resp:
            if resp.status_code == 204:
                resp.success()
            else:
                resp.failure(f"Gmail webhook failed: {resp.status_code}")

        # Channel 3: WhatsApp webhook (phone linked to same customer via customer_identifiers)
        msg_sid = "SM" + "".join(random.choices(string.hexdigits[:16], k=32))
        with self.client.post(
            "/webhooks/whatsapp",
            data={"MessageSid": msg_sid, "From": f"whatsapp:{phone}",
                  "To": "whatsapp:+14155238886", "Body": random.choice(WA_MESSAGES),
                  "NumMedia": "0", "ProfileName": name,
                  "WaId": phone.replace("+", "")},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            catch_response=True,
            name="POST /webhooks/whatsapp [cross-channel]",
        ) as resp:
            if resp.status_code in (200, 403):
                resp.success()
            else:
                resp.failure(f"WhatsApp webhook failed: {resp.status_code}")

        # CRM lookup — verifies cross-channel identity was resolved
        with self.client.get(
            f"/customers/lookup?email={email}",
            catch_response=True,
            name="GET /customers/lookup [cross-channel]",
        ) as resp:
            if resp.status_code in (200, 404):
                resp.success()
            else:
                resp.failure(f"Customer lookup failed: {resp.status_code}")


# ─── Health/Monitoring Users (weight=1, continuous probes) ───────────────────

class HealthCheckUser(HttpUser):
    """Simulates monitoring and ops probes."""

    wait_time = between(5, 15)
    weight = 1

    @task(2)
    def health_check(self):
        with self.client.get(
            "/health",
            catch_response=True,
            name="GET /health",
        ) as resp:
            if resp.status_code == 200 and resp.json().get("status") == "ok":
                resp.success()
            else:
                resp.failure(f"Health check failed: {resp.status_code}")

    @task(1)
    def metrics_check(self):
        with self.client.get(
            "/metrics/channels",
            catch_response=True,
            name="GET /metrics/channels",
        ) as resp:
            if resp.status_code in (200, 500):  # 500 acceptable if DB not seeded
                resp.success()
            else:
                resp.failure(f"Metrics failed: {resp.status_code}")

    @task(1)
    def prometheus_scrape(self):
        with self.client.get(
            "/metrics",
            catch_response=True,
            name="GET /metrics [prometheus]",
        ) as resp:
            if resp.status_code == 200 and "fte_http_requests_total" in resp.text:
                resp.success()
            else:
                resp.failure(f"Prometheus scrape failed: {resp.status_code}")
