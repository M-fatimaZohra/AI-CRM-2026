---
title: "API Reference"
sno: 07
category: reference
status: complete
---

# 07 — API Reference

```yaml
base_url:      http://localhost:8000
auto_docs:     http://localhost:8000/docs   (FastAPI Swagger UI)
content_type:  application/json  (unless noted)
```

---

## Health & Status

### `GET /health`

Returns server status and channel availability.

**Response `200`:**
```json
{
  "status": "ok",
  "timestamp": "2026-05-01T05:48:35.477803+00:00",
  "dry_run": "false",
  "environment": "development",
  "channels": {
    "email": "active",
    "whatsapp": "active",
    "web_form": "active"
  }
}
```

---

### `GET /metrics/channels`

Per-channel ticket counts and resolution rates.

**Response `200`:**
```json
{
  "channels": [
    {
      "source_channel": "email",
      "total": 237,
      "resolved": 23,
      "escalated": 155,
      "open": 59
    },
    {
      "source_channel": "web_form",
      "total": 1088,
      "resolved": 1052,
      "escalated": 3,
      "open": 33
    },
    {
      "source_channel": "whatsapp",
      "total": 186,
      "resolved": 142,
      "escalated": 38,
      "open": 6
    }
  ],
  "generated_at": "2026-05-01T06:00:00+00:00"
}
```

---

## Web Support Form

### `POST /support/submit`

Submit a new support ticket. Returns immediately (~17ms).
Agent processes in background.

**Request body:**
```json
{
  "name":     "Alice Smith",
  "email":    "alice@example.com",
  "phone":    "+12025550101",
  "subject":  "Cannot log in to dashboard",
  "category": "technical",
  "priority": "medium",
  "message":  "I keep getting a 401 error when I try to log in."
}
```

| Field | Type | Required | Validation |
|---|---|:---:|---|
| `name` | string | yes | min 2 chars |
| `email` | string (email) | yes | valid email format |
| `phone` | string | no | enables cross-channel linking |
| `subject` | string | yes | min 5 chars |
| `category` | enum | yes | `general` `technical` `billing` `feedback` `bug_report` |
| `priority` | enum | no | `low` `medium` `high` — default `medium` |
| `message` | string | yes | min 10 chars |

**Response `200`:**
```json
{
  "ticket_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "status": "processing",
  "message": "Your request is being processed."
}
```

**Response `422`** — validation failure:
```json
{
  "detail": [
    {
      "loc": ["body", "email"],
      "msg": "value is not a valid email address",
      "type": "value_error.email"
    }
  ]
}
```

---

### `GET /support/ticket/{ticket_id}`

Poll for ticket status and AI response. Used by React form (every 3s).

**Response `200` — processing:**
```json
{
  "ticket_id": "3fa85f64-...",
  "status": "processing",
  "response_text": null,
  "created_at": "2026-05-01T06:00:00+00:00"
}
```

**Response `200` — resolved:**
```json
{
  "ticket_id": "3fa85f64-...",
  "status": "resolved",
  "response_text": "Thank you for reaching out. To reset your password, visit Settings → Security → Reset Password. You'll receive an email within 2 minutes.",
  "created_at": "2026-05-01T06:00:00+00:00"
}
```

**Response `200` — escalated:**
```json
{
  "ticket_id": "3fa85f64-...",
  "status": "escalated",
  "response_text": "Your request has been escalated to our team. A human agent will follow up shortly.",
  "created_at": "2026-05-01T06:00:00+00:00"
}
```

**Response `404`** — ticket not found.

---

## Channel Webhooks

### `POST /webhooks/gmail`

Receives Gmail Pub/Sub push notification from Google Cloud.

**Request body** (Pub/Sub format):
```json
{
  "message": {
    "data": "<base64-encoded-notification>",
    "messageId": "1234567890",
    "publishTime": "2026-05-01T06:00:00Z"
  },
  "subscription": "projects/my-project/subscriptions/gmail-push-sub"
}
```

**Response `204`** — acknowledged immediately. Agent processes in background.

---

### `POST /webhooks/whatsapp`

Receives Twilio WhatsApp inbound message webhook.
Content-Type: `application/x-www-form-urlencoded`

**Form fields:**
```
MessageSid=SMxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
From=whatsapp:+12025550101
To=whatsapp:+14155238886
Body=I need help with my account
NumMedia=0
ProfileName=Alice Smith
WaId=12025550101
```

**Response `200`** — TwiML (empty response):
```xml
<?xml version="1.0" encoding="UTF-8"?><Response></Response>
```

**Response `403`** — invalid Twilio signature (production only).

---

### `POST /webhooks/whatsapp/status`

Receives Twilio delivery status callback.

**Form fields:**
```
MessageSid=SMxxxxxxxx
MessageStatus=delivered
```

**Response `200`:**
```json
{"status": "received"}
```

---

## Customer & Conversations

### `GET /customers/lookup`

Look up customer by email or phone. Returns unified profile with all conversations.

```
GET /customers/lookup?email=alice@example.com
GET /customers/lookup?phone=+12025550101
```

**Response `200`:**
```json
{
  "id": "uuid-here",
  "email": "alice@example.com",
  "phone": "+12025550101",
  "name": "Alice Smith",
  "created_at": "2026-04-30T17:40:00+00:00",
  "conversations": [
    {
      "id": "uuid-here",
      "initial_channel": "web_form",
      "status": "resolved",
      "started_at": "2026-04-30T18:00:00+00:00",
      "sentiment_score": 0.75
    },
    {
      "id": "uuid-here",
      "initial_channel": "whatsapp",
      "status": "escalated",
      "started_at": "2026-05-01T02:00:00+00:00",
      "sentiment_score": 0.22
    }
  ]
}
```

---

### `GET /conversations/{conversation_id}`

Full message history for a conversation (all inbound + outbound).

**Response `200`:**
```json
{
  "conversation_id": "uuid-here",
  "messages": [
    {
      "id": "uuid",
      "channel": "web_form",
      "direction": "inbound",
      "role": "customer",
      "content": "I need help with the API",
      "created_at": "2026-05-01T06:00:00+00:00",
      "delivery_status": "pending"
    },
    {
      "id": "uuid",
      "channel": "web_form",
      "direction": "outbound",
      "role": "agent",
      "content": "Here is how to authenticate with the API...",
      "created_at": "2026-05-01T06:00:12+00:00",
      "delivery_status": "sent"
    }
  ],
  "retrieved_at": "2026-05-01T06:00:15+00:00"
}
```

---

### `GET /metrics`  _(Prometheus format)_

Prometheus-compatible scrape endpoint. Used by monitoring stack.

```
# HELP fte_http_requests_total Total HTTP requests by path
# TYPE fte_http_requests_total counter
fte_http_requests_total{path="/support/submit"} 524
fte_http_requests_total{path="/webhooks/whatsapp"} 187
fte_http_requests_total{path="/health"} 100

# HELP fte_request_duration_p95_seconds P95 request latency by path
# TYPE fte_request_duration_p95_seconds gauge
fte_request_duration_p95_seconds{path="/support/submit"} 0.0116
fte_request_duration_p95_seconds{path="/webhooks/whatsapp"} 0.0850
```

---

> Next → [08-kubernetes-deployment.md](08-kubernetes-deployment.md)
