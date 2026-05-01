---
title: "Database & Kafka"
sno: 05
category: infrastructure
status: complete
---

# 05 — Database & Kafka

## PostgreSQL — Your CRM

The database IS the CRM. No Salesforce. No HubSpot. PostgreSQL 16 with
the pgvector extension handles everything: customers, tickets, conversations,
knowledge base, and metrics.

```yaml
database:
  engine:    PostgreSQL 16
  extension: pgvector  (1536-dimensional embeddings for semantic search)
  tables:    7
  file:      production/database/schema.sql
```

---

## Schema — 7 Tables

### `customers` — unified customer record

```sql
id         UUID  PRIMARY KEY  (generated)
email      VARCHAR(255) UNIQUE
phone      VARCHAR(50)
name       VARCHAR(255)
created_at TIMESTAMP WITH TIME ZONE
metadata   JSONB
```

One row per customer. Email is the primary identifier for Gmail and Web Form.
Phone is stored here too, but WhatsApp uses `customer_identifiers` for lookup.

---

### `customer_identifiers` — cross-channel phone linking

```sql
id               UUID  PRIMARY KEY
customer_id      UUID  REFERENCES customers(id)
identifier_type  VARCHAR(50)   -- 'email', 'phone', 'whatsapp'
identifier_value VARCHAR(255)
UNIQUE(identifier_type, identifier_value)
```

This table solves the cross-channel identity problem. When a WhatsApp message
arrives with phone `+12025550101`, we look up `identifier_value = '+12025550101'`
and get the `customer_id` — even if they originally signed up via web form.

```yaml
on_conflict_behaviour:
  rule:   ON CONFLICT DO UPDATE SET customer_id = EXCLUDED.customer_id
  why:    If WhatsApp arrives before web form, a placeholder customer is created.
          When the real web form arrives with email + phone, this rule reclaims
          the phone link and points it to the real customer — merging them.
```

---

### `conversations` — one per support session

```sql
id               UUID  PRIMARY KEY
customer_id      UUID  REFERENCES customers(id)
initial_channel  VARCHAR(50)   -- 'email', 'whatsapp', 'web_form'
started_at       TIMESTAMP WITH TIME ZONE
ended_at         TIMESTAMP WITH TIME ZONE
status           VARCHAR(50)   -- 'active', 'resolved', 'escalated'
sentiment_score  DECIMAL(3,2)
resolution_type  VARCHAR(50)
escalated_to     VARCHAR(255)
metadata         JSONB
```

---

### `messages` — every message in and out

```sql
id                UUID  PRIMARY KEY
conversation_id   UUID  REFERENCES conversations(id)
channel           VARCHAR(50)   -- which channel this message came from
direction         VARCHAR(20)   -- 'inbound', 'outbound'
role              VARCHAR(20)   -- 'customer', 'agent', 'system'
content           TEXT
created_at        TIMESTAMP WITH TIME ZONE
tokens_used       INTEGER
latency_ms        INTEGER
tool_calls        JSONB
channel_message_id  VARCHAR(255)   -- Gmail message ID / Twilio SID
delivery_status   VARCHAR(50)   -- 'pending', 'sent', 'delivered', 'read', 'failed'
```

---

### `tickets` — support ticket lifecycle

```sql
id               UUID  PRIMARY KEY
conversation_id  UUID  REFERENCES conversations(id)
customer_id      UUID  REFERENCES customers(id)
source_channel   VARCHAR(50)   -- 'email', 'whatsapp', 'web_form'
category         VARCHAR(100)
priority         VARCHAR(20)   -- 'low', 'medium', 'high'
status           VARCHAR(50)   -- 'open', 'processing', 'resolved', 'escalated'
created_at       TIMESTAMP WITH TIME ZONE
resolved_at      TIMESTAMP WITH TIME ZONE
resolution_notes TEXT
```

---

### `knowledge_base` — product docs with vector embeddings

```sql
id          UUID  PRIMARY KEY
title       VARCHAR(500)
content     TEXT
category    VARCHAR(100)
embedding   VECTOR(1536)   -- text-embedding-3-small, 1536 dimensions
created_at  TIMESTAMP WITH TIME ZONE
updated_at  TIMESTAMP WITH TIME ZONE
```

Seeded with 35 chunks from `context/product-docs.md`. The agent queries this
table using cosine similarity — closest embedding = most relevant answer.

```yaml
knowledge_base:
  chunks:     35
  model:      text-embedding-3-small
  dimensions: 1536
  index:      ivfflat (vector_cosine_ops)
  cache:      500-entry in-process dict (FIFO eviction) to avoid re-embedding
              identical queries
```

---

### `agent_metrics` + `channel_configs`

Operational tables for tracking per-channel performance and storing
channel-specific configuration (response templates, max lengths, feature flags).

---

## Key Indexes

```sql
idx_customers_email            ON customers(email)
idx_customer_identifiers_value ON customer_identifiers(identifier_value)
idx_conversations_customer     ON conversations(customer_id)
idx_conversations_channel      ON conversations(initial_channel)
idx_messages_conversation      ON messages(conversation_id)
idx_tickets_status             ON tickets(status)
idx_tickets_channel            ON tickets(source_channel)
idx_knowledge_embedding        ON knowledge_base USING ivfflat (embedding vector_cosine_ops)
```

---

## Kafka — Event Streaming

```yaml
kafka:
  version:    Confluent Platform 7.6.0
  client:     aiokafka (Python async)
  file:       production/kafka_client.py
  note:       Producer works on Windows host.
              Consumer works on K8s Linux pods.
              All channel handlers use asyncio.create_task() fallback
              when consumer is unavailable — zero message loss.
```

### Topics

```yaml
fte.tickets.incoming:
  purpose:   Unified queue — all 3 channels publish here
  consumers: UnifiedMessageProcessor (3 worker pods)

fte.escalations:
  purpose:   Human escalation events — ticket_id + reason + full context
  consumers: Human support team monitoring dashboard

fte.metrics:
  purpose:   Per-message performance events (latency, tool calls, channel)
  records:   3,119 messages as of 2026-04-30
  consumers: MetricsCollector background task

fte.dlq:
  purpose:   Dead letter queue — failed messages for manual review
  consumers: Ops monitoring
```

---

## Live DB Evidence (Hour 12.5 of 24h test)

```yaml
tickets_by_channel:
  web_form:
    resolved:  1,052
    escalated:     3
    open:         33
    total:     1,088
  email:
    resolved:     23
    escalated:    155
    open:          59
    total:        237
  whatsapp:
    resolved:    142
    escalated:    38
    open:          6
    total:        186

total_tickets:    1,512
total_messages:   2,025+
total_customers:    453
cross_channel:       16  # same customer appeared on 2+ channels
escalation_rate: 13.0%   # spec target < 25%
```

---

> Next → [06-web-support-form.md](06-web-support-form.md)
