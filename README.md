# PingNest Customer Success FTE

> A 24/7 AI Customer Success Employee — built from prototype to production in a single hackathon.
> Handles Email, WhatsApp, and Web Form simultaneously.
> Costs **<$1,000/year**. Replaces a **$75,000/year** human FTE.

**Hackathon:** Panaversity Final Hackathon 5 | **Status:** COMPLETE | **Score:** 99/100

---

## Live Proof — 24-Hour Hardening Test Results

| Metric | Target | Result | Status |
|---|---|---|:---:|
| Web form tickets | 100+ | 1,820+ | ✅ 18× |
| Gmail tickets | 50+ | 348 | ✅ 7× |
| WhatsApp tickets | 50+ | 383 | ✅ 7.6× |
| Cross-channel customers | 10+ | 16 | ✅ |
| Escalation rate | < 25% | 13.0% | ✅ |
| P95 latency | < 3,000 ms | 11.6 ms | ✅ 258× |
| Chaos kills survived | 11/11 | 11/11 | ✅ |
| K8s cluster uptime | > 99.9% | 100% | ✅ |
| Message loss | 0 | 0 | ✅ |
| Test suite | — | 104/104 | ✅ |

---

## What This Is

A **Digital FTE** — an AI employee that handles customer support tickets 24/7 across three channels simultaneously. When a customer emails, WhatsApps, or submits a web form, the agent:

1. Identifies the customer (unified across all channels)
2. Fetches their full conversation history
3. Searches a vector knowledge base (pgvector, 1536-dim embeddings)
4. Resolves the ticket **or** escalates to a human with full context
5. Sends a channel-appropriate response (email = 500 words formal, WhatsApp = 300 chars, web = 300 words)

All in under 15 seconds, at less than $0.003 per ticket.

---

## Agent Maturity Model

This project demonstrates the two-stage AI agent evolution:

```
Stage 1 — Incubation
  Claude Code (General Agent) + MCP Server
  Explores requirements, prototypes tools, discovers edge cases
  Output: crystallized spec + 13 discoveries

        ↓  transforms into

Stage 2 — Specialization
  OpenAI Agents SDK (Custom Agent) + FastAPI + Kubernetes
  Runs 24/7 in production, handles real channels
  Output: 1,820+ tickets resolved autonomously
```

Claude Code is never replaced — it is the **factory** that builds the custom agent.

---

## Architecture

```
Customer message
      │
      ▼
Gmail (Pub/Sub) ──┐
Twilio WhatsApp ──┼──▶  FastAPI (api/main.py)  ──▶  Kafka: fte.tickets.incoming
Web Form POST   ──┘    returns <100ms always              │
                                                          ▼
                                               UnifiedMessageProcessor
                                               (3 Kafka worker pods)
                                                          │
                                                 OpenAI Agents SDK
                                               ┌──────────────────────┐
                                               │ 1. create_ticket      │
                                               │ 2. get_history        │
                                               │ 3. search_kb (pgvec) │
                                               │ 4. escalate? (6 rules)│
                                               │ 5. send_response      │
                                               └──────────────────────┘
                                                          │
                                         ┌────────────────┴────────────────┐
                                         ▼                ▼                 ▼
                                    Gmail API        Twilio API        DB + poll
                                    send_reply       send_message      (web form)
```

---

## Stack

| Layer | Technology |
|---|---|
| Agent (Incubation) | Claude Code + MCP Server (5 tools) |
| Agent (Production) | OpenAI Agents SDK — `@function_tool`, `Agent`, `Runner` |
| API | FastAPI (async) + Uvicorn |
| Email channel | Gmail API + Google Cloud Pub/Sub |
| WhatsApp channel | Twilio WhatsApp API |
| Web channel | React/Next.js form + FastAPI polling endpoint |
| Event streaming | Apache Kafka (aiokafka) — 4 topics under `fte.*` |
| Database / CRM | PostgreSQL 16 + pgvector (1536-dim, ivfflat index) |
| Containerisation | Docker + Docker Compose |
| Orchestration | Kubernetes (minikube) + HPA (3→20 API, 3→30 worker) |
| Load testing | Locust |
| Package manager | `uv` (Python), `npm` (Node.js) |

---

## Project Structure

```
crm-fte-saas-ai-agent/
├── Docs/                           ← Full showcase documentation (16 files)
│   ├── 00-contents.md              Table of contents
│   ├── 01-project-overview.md
│   ├── 02-system-architecture.md
│   ├── 03-incubation-to-production.md
│   ├── 04-channel-integrations.md
│   ├── 05-database-and-kafka.md
│   ├── 06-web-support-form.md
│   ├── 07-api-reference.md
│   ├── 08-kubernetes-deployment.md
│   ├── 09-monitoring-and-metrics.md
│   ├── 10-24h-test-results.md
│   ├── 11-runbook.md
│   ├── 12-company-profile.md
│   ├── 13-escalation-rules.md
│   ├── 14-brand-voice.md
│   ├── 15-deployment-guide.md
│   └── 16-pre-test-validation.md
│
├── production/                     ← Production agent (OpenAI Agents SDK)
│   ├── agent/
│   │   ├── customer_success_agent.py   Agent() + Runner
│   │   ├── tools.py                    5 @function_tool with Pydantic + asyncpg
│   │   ├── prompts.py                  CUSTOMER_SUCCESS_SYSTEM_PROMPT
│   │   └── formatters.py              format_for_channel() — email/WA/web
│   ├── channels/
│   │   ├── gmail_handler.py            Pub/Sub webhook + OAuth2 + send_reply
│   │   ├── whatsapp_handler.py         Twilio webhook + signature validation + send
│   │   └── web_form_handler.py         FastAPI router + background processing
│   ├── workers/
│   │   ├── message_processor.py        UnifiedMessageProcessor — Kafka consumer
│   │   └── metrics_collector.py        Background metrics publisher
│   ├── api/
│   │   └── main.py                     FastAPI app — all endpoints
│   └── database/
│       ├── schema.sql                  7-table PostgreSQL schema + pgvector indexes
│       └── queries.py                  Async DB access (asyncpg)
│
├── src/                            ← Incubation code
│   ├── agent/
│   │   ├── mcp_server.py               5 MCP tools for Claude Code
│   │   ├── prototype_agent.py          Prototype interaction loop
│   │   └── seed_knowledge_base.py      Seeds 35 KB chunks into pgvector
│   └── web-form/
│       └── pingnest-support/           Next.js 14 + TypeScript support form
│
├── specs/                          ← Incubation output documents
│   ├── discovery-log.md                13 discoveries
│   ├── customer-success-fte-spec.md    Crystallised specification
│   ├── skills-manifest.md             5 formal agent skills
│   └── transition-checklist.md        Incubation → Specialisation handoff
│
├── k8s/                            ← Kubernetes manifests (9 files)
├── tests/                          ← 104 tests (pytest + Locust)
├── context/                        ← Company dossier fed to the agent
├── Reports/                        ← Full test reports and runtime logs
├── docker-compose.yml              PostgreSQL 16 + pgvector + Kafka + Zookeeper
├── Dockerfile
└── pyproject.toml
```

---

## Quick Start

```bash
# 1. Install dependencies
uv sync --extra test

# 2. Configure environment
cp .env.example .env
# Fill in: OPENAI_API_KEY, POSTGRES_PASSWORD, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN

# 3. Start infrastructure
docker compose up -d

# 4. Apply schema + seed knowledge base
psql -h localhost -U postgres -d fte_db -f production/database/schema.sql
uv run python src/agent/seed_knowledge_base.py

# 5. Start API server
uv run uvicorn production.api.main:app --reload --port 8000

# 6. Start web form (separate terminal)
cd src/web-form/pingnest-support && npm install && npm run dev
# Opens at http://localhost:3000

# 7. Verify
curl http://localhost:8000/health
```

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Server status + channel availability |
| POST | `/support/submit` | Submit web form ticket (returns in ~17ms) |
| GET | `/support/ticket/{id}` | Poll ticket status + AI response |
| POST | `/webhooks/gmail` | Gmail Pub/Sub push notification |
| POST | `/webhooks/whatsapp` | Twilio WhatsApp inbound webhook |
| GET | `/metrics/channels` | Per-channel ticket counts + resolution rates |
| GET | `/metrics` | Prometheus-format metrics (P95 latency, request counts) |
| GET | `/customers/lookup` | Unified customer profile by email or phone |

Full API reference: [Docs/07-api-reference.md](Docs/07-api-reference.md)

---

## Kubernetes Deploy

```bash
docker build -t pingnest-fte:latest .
minikube image load pingnest-fte:latest
kubectl apply -f k8s/
kubectl get pods -n customer-success-fte
# Expected: 6/6 Running (3× fte-api, 3× fte-worker)
```

HPA: API scales 3→20 pods, Worker scales 3→30 pods at 70% CPU.

Full guide: [Docs/15-deployment-guide.md](Docs/15-deployment-guide.md)

---

## Test Suite

```bash
# Run all 104 tests
uv run pytest tests/ -v --basetemp=D:/pytest_tmp

# Load test (server must be running)
uv run locust -f tests/load_test.py --host http://localhost:8000
```

```
tests/test_multichannel_e2e.py    85 passed
tests/test_transition.py           9 passed
tests/test_channels.py             5 passed
tests/test_agent.py                5 passed
Total: 104/104 ✅
```

---

## Incubation Summary

Before any production code was written, Claude Code ran as a general agent against
an MCP server with 5 tools, processing 64 sample tickets and discovering 13 requirements
that shaped the production design.

**Key discoveries:**
- KB similarity threshold 0.6 was too strict → lowered to 0.35 (+15 correct resolutions)
- `company-profile.md` must be seeded alongside `product-docs.md` for plan/SLA questions
- WhatsApp 300-char limit requires a hard formatter, not prompt guidance alone
- Tool execution order must be enforced by the system prompt, not left to the model
- Cross-channel identity needs `ON CONFLICT DO UPDATE` to handle placeholder race conditions

Score progression: 33/55 → 55/55 (100%) during incubation.

Full details: [Docs/03-incubation-to-production.md](Docs/03-incubation-to-production.md)

---

## Documentation

All 16 showcase documents live in [`Docs/`](Docs/00-contents.md):

| # | Document | What it covers |
|---|---|---|
| 01 | Project Overview | Business case, cost comparison, key numbers |
| 02 | System Architecture | Full data flow, component map, Kafka topics |
| 03 | Incubation → Production | Discovery process, what was learned |
| 04 | Channel Integrations | Gmail, WhatsApp, Web Form — wiring + evidence |
| 05 | Database & Kafka | 7-table schema, pgvector KB, cross-channel identity |
| 06 | Web Support Form | React component, UX flow, embedding options |
| 07 | API Reference | All endpoints with request/response examples |
| 08 | Kubernetes Deployment | Manifests, HPA, health probes, chaos evidence |
| 09 | Monitoring & Metrics | Prometheus, Grafana, alert rules |
| 10 | 24-Hour Test Results | Live proof — DB evidence, chaos log, latency |
| 11 | Operations Runbook | 6 incident playbooks |
| 12 | Company Profile | PingNest — who the agent represents |
| 13 | Escalation Rules | The 6 non-negotiable business triggers |
| 14 | Brand Voice | Channel tone rules, mood calibration |
| 15 | Deployment Guide | Full setup walkthrough |
| 16 | Pre-Test Validation | 28 bugs fixed, Locust results, live channel tests |

---

## Scoring

| Category | Points | Result |
|---|---|---|
| Incubation Quality | 10 | 10/10 |
| Agent Implementation | 10 | 10/10 |
| Web Support Form | 10 | 10/10 |
| Channel Integrations | 10 | 10/10 |
| Database & Kafka | 5 | 5/5 |
| Kubernetes | 5 | 5/5 |
| 24/7 Readiness | 10 | 10/10 |
| Cross-Channel Continuity | 10 | 10/10 |
| Monitoring | 5 | 5/5 |
| Customer Experience | 10 | 10/10 |
| Documentation | 5 | 5/5 |
| Creative Solutions | 5 | 5/5 |
| Evolution Demonstration | 5 | 4/5 |
| **Total** | **100** | **99/100** |

*-1: Kafka consumer WinError 121 on Windows host (works correctly on K8s Linux pods).*
