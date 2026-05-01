---
title: "System Architecture"
sno: 02
category: foundation
status: complete
---

# 02 — System Architecture

## Full Data Flow

```
INTAKE LAYER
────────────────────────────────────────────────────────────────
  Gmail inbox          WhatsApp message       Web form POST
  (real email)         (Twilio sandbox)       (React → Next.js)
       │                     │                      │
  Pub/Sub push         Twilio webhook         /support/submit
  → /webhooks/gmail    → /webhooks/whatsapp   FastAPI endpoint
       │                     │                      │
       └─────────────────────┴──────────────────────┘
                              │
                       FastAPI main.py
                       asyncio.create_task()
                       (returns 204/TwiML/200 immediately)
                              │
                    ┌─────────┴──────────┐
                    │   Kafka available?  │
                    └──┬──────────────┬──┘
                   Yes │              │ No (Windows host)
                       ▼              ▼
              fte.tickets.incoming   Direct
              Kafka topic            asyncio task

PROCESSING LAYER
────────────────────────────────────────────────────────────────
                              │
                   UnifiedMessageProcessor
                   (Kafka consumer — 3 worker pods)
                              │
                   resolve_customer()          ← PostgreSQL
                   get_or_create_conversation() ← PostgreSQL
                   store inbound message        ← PostgreSQL
                              │
                              ▼
                   OpenAI Agent.run()  (gpt-4o, max_turns=10)
                   ┌──────────────────────────────────────┐
                   │  1. create_ticket                    │ ← PostgreSQL
                   │  2. get_customer_history             │ ← PostgreSQL
                   │  3. search_knowledge_base            │ ← pgvector
                   │  4. escalate_to_human  (if triggered)│ ← PostgreSQL + Kafka
                   │  5. send_response      (always last) │ ← channel API
                   └──────────────────────────────────────┘

RESPONSE LAYER
────────────────────────────────────────────────────────────────
                              │
              ┌───────────────┼───────────────┐
              ▼               ▼               ▼
         Gmail API        Twilio API     Store in DB
         send_reply()     send_message() + /support/ticket/{id}
                                           polling endpoint
```

---

## Component Map

```yaml
production/
  api/
    main.py:              FastAPI app — all webhooks, health, metrics endpoints
  agent/
    customer_success_agent.py:  Agent() definition + handle_ticket() entry point
    tools.py:             5 @function_tool with Pydantic validation
    prompts.py:           CUSTOMER_SUCCESS_SYSTEM_PROMPT
    formatters.py:        format_for_channel(email | whatsapp | web_form)
  channels/
    gmail_handler.py:     GmailHandler — Pub/Sub webhook + OAuth + send_reply
    whatsapp_handler.py:  WhatsAppHandler — Twilio webhook + signature validation + send
    web_form_handler.py:  FastAPI router — /support/submit + /support/ticket/{id}
  workers/
    message_processor.py: UnifiedMessageProcessor — Kafka consumer loop
    metrics_collector.py: Background task — publishes to fte.metrics every 60s
  database/
    schema.sql:           7-table PostgreSQL schema + pgvector indexes
    queries.py:           All async DB functions (asyncpg connection pool)
  kafka_client.py:        FTEKafkaProducer + FTEKafkaConsumer + DLQ

src/
  agent/
    mcp_server.py:        Incubation MCP server (5 tools — Claude Code prototype)
    prototype_agent.py:   Incubation agent loop (55/55 tickets)
  web-form/pingnest-support/
    components/SupportForm.tsx:   React form (470 lines, TypeScript)
    app/api/support/:             Next.js proxy routes to FastAPI

k8s/                      9 Kubernetes manifests
tests/                    104 tests across 5 files
```

---

## Kafka Topics

```yaml
fte.tickets.incoming:           All inbound messages — unified queue for all 3 channels
fte.channels.email.inbound:     Gmail-specific inbound events
fte.channels.whatsapp.inbound:  WhatsApp-specific inbound events
fte.channels.webform.inbound:   Web form-specific inbound events
fte.channels.email.outbound:    Gmail replies sent
fte.channels.whatsapp.outbound: WhatsApp replies sent
fte.escalations:                Human escalation events with full context
fte.metrics:                    Per-message latency, tool call counts, sentiment
fte.dlq:                        Dead letter queue — failed processing for manual review
```

---

## Agent Tool Execution Order

The system prompt **enforces** this exact order on every ticket:

```
Step 1  create_ticket          → log interaction first (always)
Step 2  get_customer_history   → check cross-channel context (always)
Step 3  search_knowledge_base  → pgvector similarity search (if product question)
Step 4  escalate_to_human      → only when triggered (see rules below)
Step 5  send_response          → final action, always via this tool
```

The agent is **never** allowed to reply directly. Every response goes through
`send_response`, which routes to the correct channel API and stores the message.

---

## Hard Escalation Rules

```yaml
escalation_triggers:
  pricing_inquiry:    any question about price, cost, plan, upgrade
  refund_request:     any mention of refund, money back, charge dispute
  legal_threat:       keywords — lawyer, legal, sue, attorney, court
  negative_sentiment: sentiment_score < 0.30  (LLM-scored)
  knowledge_gap:      2 failed KB searches with no relevant results
  human_requested:    customer sends "human", "agent", "representative"
```

---

## Channel Response Constraints

```yaml
email:
  style:      formal — Dear Customer greeting + signature block
  max_length: 500 words
  sent_via:   Gmail API send_reply()

whatsapp:
  style:      conversational — concise, no formal greeting
  max_length: 300 characters preferred  (hard limit 1,600 chars per Twilio)
  sent_via:   Twilio messages.create()

web_form:
  style:      semi-formal
  max_length: 300 words
  sent_via:   stored in DB, polled by React form every 3 seconds
```

---

## Infrastructure Stack

```yaml
local_dev:
  docker_compose:
    - postgres:16-alpine  (+ pgvector extension)
    - confluentinc/cp-kafka:7.6.0
    - confluentinc/cp-zookeeper:7.6.0
    - provectuslabs/kafka-ui
    - dpage/pgadmin4

kubernetes:
  platform:   minikube  (local)
  namespace:  customer-success-fte
  api_pods:   3 replicas  (scale to 20 at 70% CPU)
  worker_pods: 3 replicas (scale to 30 at 70% CPU)
  probes:     /health liveness + readiness on all API pods
```

---

> Next → [03-incubation-to-production.md](03-incubation-to-production.md)
