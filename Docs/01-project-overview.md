---
title: "Project Overview"
sno: 01
category: foundation
status: complete
---

# 01 — Project Overview

## The Business Problem

A growing SaaS company (PingNest) is drowning in customer support inquiries.
They have one human Customer Success employee costing:

```yaml
human_fte_cost:
  salary:   $75,000 / year
  benefits: $15,000 / year
  training: $5,000  / year
  total:    $95,000 / year
  coverage: 40 hrs/week, 5 days/week, one timezone
```

Customers contact them from three different channels simultaneously.
One person cannot be everywhere at once. Response times suffer. Customers
get frustrated. Tickets pile up overnight.

---

## The Solution

A **Digital FTE** — a 24/7 AI Customer Success Employee that:

- Answers product questions from three channels simultaneously
- Tracks every interaction in a PostgreSQL CRM it manages itself
- Escalates the right cases to humans (pricing, legal, angry customers)
- Identifies the same customer across channels and preserves their history
- Costs less than $1,000/year to operate

```yaml
digital_fte_cost:
  openai_api:    ~$600 / year  (at current ticket volume)
  infrastructure: ~$300 / year  (cloud hosting)
  total:          ~$900 / year
  coverage:       24 hrs/day, 7 days/week, all timezones
  savings:        $94,100 / year vs human FTE
```

---

## Three Channels, One Agent

```
Customer contacts PingNest via...

  Gmail (email)          WhatsApp (mobile)       Web Form (website)
       │                       │                        │
       ▼                       ▼                        ▼
  Gmail Pub/Sub          Twilio Webhook           FastAPI POST
  push notification       (form-encoded)          /support/submit
       │                       │                        │
       └───────────────────────┴────────────────────────┘
                                │
                                ▼
                    Unified Kafka Topic
                    fte.tickets.incoming
                                │
                                ▼
                    OpenAI Customer Success Agent
                    (same agent, all channels)
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
             Resolve via KB           Escalate to human
             → reply via              → flag in DB
               same channel            + Kafka event
```

---

## Key Numbers (Live — 12 hours of testing)

```yaml
tickets_processed:
  web_form:       1,088   # target was 100+
  email:            237   # target was  50+
  whatsapp:         187   # target was  50+
  total:          1,512

cross_channel_customers:  16   # target was 10+
escalation_rate:       13.0%   # target was <25%
latency_p95_submit:   11.6 ms  # target was <3,000 ms
chaos_kills_survived: 11 / 11
test_suite:         104 / 104  # all passing
```

---

## What Was Built (5-Part Build)

| Part | What | Outcome |
|:----:|------|---------|
| 1 | Foundation — Docker, PostgreSQL, Kafka, context dossier | Infrastructure running |
| 2 | Incubation — Claude Code prototype + MCP server | 55/55 prototype tickets passed |
| 3 | Specialization — OpenAI SDK agent, channel handlers, web form | Live channels confirmed |
| 4 | Kubernetes + Tests | 104/104 tests, 6/6 pods running |
| 5 | 24-Hour Hardening | All spec targets exceeded by 3–10× |

---

## Technology at a Glance

```yaml
agent:          OpenAI Agents SDK  (gpt-4o, @function_tool)
prototype:      Claude Code + MCP Server  (incubation phase)
api:            FastAPI + Uvicorn
database:       PostgreSQL 16 + pgvector extension
streaming:      Apache Kafka (aiokafka)
email:          Gmail API + Google Cloud Pub/Sub
whatsapp:       Twilio WhatsApp API
web_form:       React / Next.js (TypeScript, 470 lines)
orchestration:  Kubernetes  (minikube, 9 manifests)
load_testing:   Locust
package_mgr:    uv  (Python), npm  (Node.js)
```

---

> Next → [02-system-architecture.md](02-system-architecture.md)
