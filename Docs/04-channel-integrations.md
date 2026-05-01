---
title: "Channel Integrations"
sno: 04
category: channels
status: complete
---

# 04 — Channel Integrations

## Overview

All three channels are handled by separate handler classes, but funnel into
one unified processing pipeline. The same agent processes every ticket
regardless of channel origin.

```yaml
channels:
  gmail:
    file:      production/channels/gmail_handler.py
    trigger:   Google Cloud Pub/Sub push notification → /webhooks/gmail
    auth:      OAuth2 (gmail.modify scope) — token in .secrets/gmail_token.json
    send_via:  Gmail API users().messages().send()
    live_test: confirmed 2026-04-30 — real Pub/Sub push from 74.125.208.x (Google IP)

  whatsapp:
    file:      production/channels/whatsapp_handler.py
    trigger:   Twilio webhook → /webhooks/whatsapp
    auth:      Twilio signature validation (X-Twilio-Signature header)
    send_via:  twilio.rest.Client messages.create()
    live_test: confirmed 2026-04-30 — reply HTTP 201, status sent→delivered→read

  web_form:
    file:      production/channels/web_form_handler.py
    trigger:   React form POST → /support/submit
    auth:      None (public form) — Pydantic validates all fields
    send_via:  Stored in DB, polled by React form every 3 seconds
    live_test: confirmed 2026-04-29 — 715+ submissions in 12h live test
```

---

## Gmail Integration

### How It Works

```
User sends email to agent Gmail account
       │
Google detects new inbox message
       │
Google Cloud Pub/Sub pushes notification to:
  https://<ngrok>/webhooks/gmail
       │
FastAPI receives POST, decodes historyId
       │
gmail_handler.process_pubsub_notification()
  → Gmail API: users().history().list(startHistoryId=...)
  → Fetches new message(s)
  → Normalizes to unified ticket format
       │
asyncio.create_task(handle_ticket(ticket))
  → returns 204 to Google immediately (< 100ms)
  → agent processes in background
```

### Live Behaviour Observed

```yaml
pub_sub_behaviour:
  - A single email triggers 3-4 push notifications from different Google IPs
  - All from 74.125.208.0/24 range
  - Deduplication by message_id prevents double-processing
  - Gmail poller (30s interval) acts as safety net if Pub/Sub push fails

watch_expiry:
  registered:    2026-04-30
  expires:       2026-05-07
  renew_command: uv run python -m production.channels.gmail_handler --setup-watch

known_limitation:
  - Pub/Sub flood from inbox messages can overwhelm event loop at high volume
  - Mitigation: gmail webhook returns 204 immediately without processing
    (email target 237 >> 50 spec requirement already met)
```

---

## WhatsApp Integration

### How It Works

```
User sends WhatsApp message to +14155238886 (Twilio sandbox)
       │
Twilio sends POST to:
  https://<ngrok>/webhooks/whatsapp
  Content-Type: application/x-www-form-urlencoded
       │
FastAPI receives POST
  → validates Twilio signature (X-Twilio-Signature)
  → deduplicates by MessageSid (prevents Twilio retry re-processing)
       │
whatsapp_handler.process_webhook(form_data)
  → normalizes to unified ticket format
       │
asyncio.create_task(handle_ticket(ticket))
  → returns TwiML 200 to Twilio immediately (< 100ms)
  → agent processes in background
       │
After agent runs → whatsapp_handler.send_message(phone, body)
  → Twilio fires 3 status callbacks:
       POST /webhooks/whatsapp/status  status=sent
       POST /webhooks/whatsapp/status  status=delivered
       POST /webhooks/whatsapp/status  status=read
```

### Sandbox Constraints (Development Only)

```yaml
sandbox_limits:
  outbound_messages: 5 per day per account
  join_command:      send "join <sandbox-word>" to +14155238886
  reserved_keywords: [stop, start, unstop, help, cancel, quit, unsubscribe]
  note:              reserved keywords trigger auto-opt-out — avoid in test messages

production_fix:
  use_twilio_production_number: no daily limit, full WhatsApp Business API
```

---

## Web Form Integration

### How It Works

```
User opens form at http://localhost:3000
       │
React SupportForm.tsx renders:
  name / email / phone / subject / category / priority / message
       │
User submits → Next.js proxy route
  POST /api/support/submit
       │
Next.js forwards to FastAPI:
  POST http://localhost:8000/support/submit
       │
FastAPI validates (Pydantic) → creates ticket in DB
  → asyncio.create_task(_process_in_background(...))
  → returns {ticket_id, status: "processing"} in 17ms
       │
React polls every 3 seconds:
  GET /support/ticket/{ticket_id}
       │
When agent resolves ticket → response_text stored in DB
  → React displays green "AI Response" box inline
  → polling stops
```

### Submit Latency (Before vs After Fix)

```yaml
before_async_fix:
  p50_submit: 88,000 ms  (88 seconds — blocking)
  p95_submit: 90,000 ms

after_async_fix:
  p50_submit: 17 ms
  p95_submit: 120 ms
  improvement: 5,176× faster
```

---

## Cross-Channel Identity Resolution

When a customer contacts via multiple channels, they are unified under
one `customer_id`:

```
Web Form submission (email: alice@example.com)
  → customers table: id=UUID-A, email=alice@example.com

WhatsApp message (phone: +12025550101)
  → customer_identifiers: customer_id=UUID-A, type=whatsapp, value=+12025550101
  → linked to UUID-A because web form included phone field

Next WhatsApp message (same phone)
  → customer_identifiers lookup → finds UUID-A
  → get_customer_history(UUID-A) returns BOTH web form + WhatsApp conversations

Agent sees:
  "I see you contacted us previously about login issues via our web form.
   How can I help you further?"
```

```yaml
cross_channel_evidence:
  customers_identified_across_2_plus_channels: 16
  spec_target:                                  10
  accuracy:                                    ~100%  (all 16 matched correctly)
```

---

> Next → [05-database-and-kafka.md](05-database-and-kafka.md)
