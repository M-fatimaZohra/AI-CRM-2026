# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## CRITICAL RULE — INCUBATION MUST BE COMPLETE BEFORE SPECIALIZATION

**This rule was set by the user on 2026-04-19 and MUST be respected in every session.**

> You CANNOT work on Specialization (Part 3 production code, Part 4 Kubernetes/tests, Part 5 hardening)
> until Incubation (Part 2) is confirmed 100% complete per the spec checklist on Page 8 of
> `Hackathon-5-context.md`.

### Incubation is complete ONLY when ALL of these are confirmed:

- [x] Working prototype that handles customer queries from any channel (via Claude Code + MCP, not just a script)
- [x] `specs/discovery-log.md` — requirements discovered during exploration (11 entries, minimum 10)
- [x] `specs/customer-success-fte-spec.md` — crystallized specification
- [x] MCP server with 5+ tools built AND tested with Claude Code connected — confirmed 2026-04-20: all 5 tools exercised across email, whatsapp, web_form channels end-to-end
- [x] `specs/skills-manifest.md` — 5 skills per Exercise 1.5 (Knowledge, Sentiment, Escalation, Channel Adaptation, Customer Identification)
- [x] Channel-specific response templates discovered and documented
- [x] Test dataset: 20+ edge case tickets per channel (email=23, whatsapp=21, web_form=20 — total 64)
- [x] `specs/transition-checklist.md` — all 6 sections filled

### Project Structure (spec-aligned, updated 2026-04-20):
```
project-root/
├── context/              # dossier input files
├── src/
│   ├── agent/            # mcp_server.py, prototype_agent.py, seed_knowledge_base.py
│   ├── channels/         # (ready for incubation channel work)
│   └── web-form/         # pingnest-support/ React form
├── tests/                # incubation test result JSONs
└── specs/                # all 4 spec documents
```

### MCP Server path (in ~/.claude.json):
`src/agent/mcp_server.py` — requires Claude Code restart to reconnect after path change.

### Current Incubation Status (2026-04-20):
- Structure fixed to match spec ✅
- web_form tickets now 20 ✅
- **INCUBATION COMPLETE** — all 5 MCP tools confirmed working across email, whatsapp, web_form channels ✅
  - search_knowledge_base fix: replaced OpenAI httpx call with PostgreSQL FTS (Windows MCP subprocess compatibility)
  - Debug logging added to src/agent/mcp_debug.log for diagnostics
  - Full flows tested: email resolve, whatsapp resolve, web_form escalate (refund)

### How to verify incubation is done:
Check off every item above, then confirm with the user before proceeding to Specialization.

---

## Project Identity

**Hackathon 5 — The CRM Digital FTE Factory**
Build a 24/7 Customer Success AI Employee (Digital FTE) for a SaaS company.
Full spec in `Hackathon-5-context.md` (all 63 pages extracted from the PDF).

This is the **5th and final hackathon** in the Panaversity series. Hackathon 0 (Personal AI Employee) lives at `../../Hackathon-0/fte-Autonomus-employ/` and contains reusable utilities — see the "Code Reuse" section below.

**Reference context files:**
- `Hackathon-5-context.md` — full hackathon spec (source of truth for requirements, schemas, code templates)
- `../../Hackathon-0/fte-Autonomus-employ/README.md` — H0 architecture overview
- `../../Hackathon-0/fte-Autonomus-employ/Hackathoncontext.md` — H0 concept document

---

## The Business Problem

Replace a $75,000/year human Customer Success FTE with a Digital FTE at <$1,000/year.
The agent handles support tickets 24/7 from three channels simultaneously:

| Channel | Integration | Student Builds |
|---|---|---|
| Gmail | Gmail API + Google Cloud Pub/Sub webhooks | Webhook handler |
| WhatsApp | Twilio WhatsApp API | Webhook handler |
| Web Form | Next.js React component | Complete form UI + FastAPI endpoint |

---

## Agent Maturity Model (Core Concept)

```
Stage 1 — Incubation   : Claude Code (General Agent) explores, prototypes, discovers requirements
Stage 2 — Specialization: OpenAI Agents SDK (Custom Agent) runs 24/7 in production
```

**Critical:** Claude Code is NEVER replaced. It is the factory that BUILDS the Custom Agent.
During Specialization, Claude Code writes the OpenAI SDK code, FastAPI endpoints, Kubernetes
manifests, and all production infrastructure.

---

## Planned 5-Part Build Breakdown

### Part 1 — Foundation & Dossier (2-3 hrs)
- Project structure scaffold (`production/`, `context/`, `specs/`, `tests/`, `k8s/`)
- Docker Compose: PostgreSQL 16 + pgvector + Kafka + Zookeeper
- `.env` setup with all required secrets
- Fake SaaS company context files: `company-profile.md`, `product-docs.md`, `sample-tickets.json` (50+ tickets), `escalation-rules.md`, `brand-voice.md`
- Database schema (`schema.sql`) — customers, conversations, messages, tickets, knowledge_base, channel_configs, agent_metrics

### Part 2 — Incubation: Claude Code Prototype (6-8 hrs)
- `mcp_server.py` with 5 tools: `search_knowledge_base`, `create_ticket`, `get_customer_history`, `escalate_to_human`, `send_response`
- Core agent loop: channel normalization → knowledge search → response → escalation decision
- Channel-aware response formatting (Email=formal/500w, WhatsApp=concise/300c, Web=semi-formal/300w)
- `specs/discovery-log.md` — document all edge cases found
- `specs/customer-success-fte-spec.md` — crystallized specification
- `specs/transition-checklist.md` — extracted prompts, edge cases, performance baseline

### Part 3 — Specialization: Production Agent (8-10 hrs)
- `production/agent/customer_success_agent.py` — OpenAI Agents SDK with `@function_tool`
- `production/channels/gmail_handler.py` — Gmail API + Pub/Sub push notification handler
- `production/channels/whatsapp_handler.py` — Twilio WhatsApp webhook + send
- `production/channels/web_form_handler.py` — FastAPI router + `SupportFormSubmission` Pydantic model
- `web-form/SupportForm.jsx` — React/Next.js embeddable support form (REQUIRED deliverable)
- `production/kafka_client.py` — `FTEKafkaProducer` + `FTEKafkaConsumer` with all topic definitions
- `production/workers/message_processor.py` — `UnifiedMessageProcessor` Kafka consumer
- `production/api/main.py` — FastAPI with `/webhooks/gmail`, `/webhooks/whatsapp`, `/support/submit`, `/metrics/channels`

### Part 4 — Kubernetes & Integration Tests (4-6 hrs)
- `k8s/` manifests: namespace, configmap, secrets, deployment-api (3 replicas), deployment-worker (3 replicas), service, ingress, HPA (api: 3→20, worker: 3→30 pods at 70% CPU)
- `tests/test_multichannel_e2e.py` — web form, email, WhatsApp, cross-channel continuity tests
- `tests/load_test.py` — Locust load test
- `tests/test_transition.py` — verify agent behavior matches incubation

### Part 5 — Hardening & 24-Hour Test (4-6 hrs)
- Chaos testing: random pod kills every 2 hours
- 24-hour test: 100+ web forms, 50+ Gmail, 50+ WhatsApp, 10+ cross-channel customers
- Target metrics: uptime >99.9%, P95 latency <3s, escalation rate <25%, cross-channel ID >95%, zero message loss

---

## Planned Production File Structure

```
production/
├── agent/
│   ├── customer_success_agent.py   # OpenAI Agents SDK Agent definition
│   ├── tools.py                    # All @function_tool with Pydantic validation
│   ├── prompts.py                  # CUSTOMER_SUCCESS_SYSTEM_PROMPT
│   └── formatters.py               # format_for_channel() per Email/WA/Web
├── channels/
│   ├── gmail_handler.py            # GmailHandler — Pub/Sub webhook + send_reply
│   ├── whatsapp_handler.py         # WhatsAppHandler — Twilio webhook + send_message
│   └── web_form_handler.py         # FastAPI router /support/submit + /support/ticket/{id}
├── workers/
│   ├── message_processor.py        # UnifiedMessageProcessor — Kafka consumer loop
│   └── metrics_collector.py        # Background metrics publisher
├── api/
│   └── main.py                     # FastAPI app — all webhooks + health + metrics
├── database/
│   ├── schema.sql                  # Full PostgreSQL schema with pgvector indexes
│   ├── migrations/
│   └── queries.py                  # Async database access functions
├── tests/
│   ├── test_agent.py
│   ├── test_channels.py
│   ├── test_transition.py          # Edge cases from incubation
│   ├── test_multichannel_e2e.py    # Integration tests per channel
│   └── load_test.py                # Locust load test
├── k8s/                            # Kubernetes manifests
├── web-form/
│   └── SupportForm.jsx             # Required React component
├── context/                        # SaaS company dossier (incubation input)
├── specs/                          # Crystallized requirements (incubation output)
├── Dockerfile
├── docker-compose.yml              # Local dev: Postgres + pgvector + Kafka
└── requirements.txt
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Agent (Incubation) | Claude Code — MCP server prototype |
| Agent (Production) | OpenAI Agents SDK — `@function_tool`, `Agent`, `Runner` |
| API | FastAPI (async) + Uvicorn |
| Channel: Email | Gmail API (google-auth, google-api-python-client) + Google Cloud Pub/Sub |
| Channel: WhatsApp | Twilio WhatsApp API (twilio Python SDK) |
| Channel: Web | React/Next.js form + FastAPI endpoint |
| Event Streaming | Apache Kafka (aiokafka) — topics under `fte.*` namespace |
| Database / CRM | PostgreSQL 16 + pgvector extension (asyncpg) |
| Containerization | Docker + Docker Compose |
| Orchestration | Kubernetes (minikube for local) + HPA |
| Load Testing | Locust |
| Package Manager | `uv` for Python, `npm` for Node.js |

---

## Key Environment Variables

```bash
# OpenAI
OPENAI_API_KEY=

# Gmail
GMAIL_CREDENTIALS_PATH=.secrets/gmail_credentials.json
GMAIL_TOKEN_PATH=.secrets/gmail_token.json
GMAIL_PUBSUB_TOPIC=projects/{project_id}/topics/gmail-push

# Twilio (WhatsApp)
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886  # Sandbox number

# PostgreSQL
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=fte_db
POSTGRES_USER=postgres
POSTGRES_PASSWORD=

# Kafka
KAFKA_BOOTSTRAP_SERVERS=localhost:9092

# App
DRY_RUN=true          # Set false only in production
ENVIRONMENT=development
LOG_LEVEL=INFO
```

---

## Common Commands

```bash
# Start local infrastructure (PostgreSQL + pgvector + Kafka)
docker compose up -d

# Apply database schema
psql -h localhost -U postgres -d fte_db -f production/database/schema.sql

# Install Python dependencies
uv sync

# Run FastAPI dev server
uv run uvicorn production.api.main:app --reload --port 8000

# Run all tests
uv run pytest tests/ -v

# Run single test file
uv run pytest tests/test_transition.py -v

# Run a single test
uv run pytest tests/test_agent.py::TestTransitionFromIncubation::test_edge_case_pricing_escalation -v

# Load test (after server is running)
uv run locust -f tests/load_test.py --host http://localhost:8000

# Gmail OAuth (one-time setup)
uv run python production/channels/gmail_handler.py --auth-only

# Kubernetes local deploy
kubectl apply -f k8s/
kubectl get pods -n customer-success-fte

# Check API health
curl http://localhost:8000/health
curl http://localhost:8000/metrics/channels
```

---

## Code Reuse from Hackathon 0

These files from `../../Hackathon-0/fte-Autonomus-employ/level-silver/` can be **copied directly** with minimal changes:

| H0 File | Copy To | Notes |
|---|---|---|
| `base_watcher.py` | `production/utils/base_watcher.py` | Generic ABC — no changes needed |
| `backoff.py` | `production/utils/backoff.py` | Pure utility — copy as-is |
| `id_tracker.py` | `production/utils/id_tracker.py` | Deduplication logic — copy as-is |
| `logger.py` | `production/utils/logger.py` | Adapt: swap vault path for Kafka metrics topic |

These H0 files are **architecturally different** and should NOT be copied:

| H0 File | H5 Replacement | Reason |
|---|---|---|
| `whatsapp_watcher.js` (Baileys) | `production/channels/whatsapp_handler.py` (Twilio) | H0 = browser automation; H5 = official Twilio webhook API — inverted architecture |
| `gmail_watcher.py` (polling loop) | `production/channels/gmail_handler.py` (Pub/Sub webhook) | H0 = pulls; H5 = Google pushes to FastAPI endpoint |
| `orchestrator.py` (file watcher) | `production/workers/message_processor.py` (Kafka consumer) | H0 = watches folders; H5 = consumes Kafka topic |
| `dashboard_updater.py` | Database queries in `production/database/queries.py` | H0 = Obsidian `.md`; H5 = PostgreSQL |
| `approval_watcher.py` | `escalate_to_human` tool + Kafka escalation event | H0 = file-move HITL; H5 = DB status + Kafka |

The Gmail OAuth2 **auth flow** in `gmail_watcher.py` (the `--auth-only` block using `InstalledAppFlow`) is reusable.

---

## Prerequisites Checklist

Before starting:

- [ ] Twilio account with WhatsApp Sandbox enabled
- [ ] Google Cloud project with Gmail API + Pub/Sub API enabled (same project as H0)
- [ ] OpenAI API key (for Agents SDK — separate from Anthropic)
- [ ] Docker Desktop running (for PostgreSQL 16 + pgvector + Kafka)
- [ ] `uv` installed (`pip install uv`)
- [ ] minikube installed for Kubernetes (Part 4)

Available from Hackathon 0:
- [x] Google Cloud project + Gmail OAuth credentials
- [x] Python 3.13 + `uv` configured
- [x] Node.js v20+ installed
- [x] Docker Desktop installed

---

## Critical Architecture Decisions

**PostgreSQL IS the CRM.** No Salesforce, HubSpot, or external CRM. The schema's `customers`, `conversations`, `tickets`, `messages` tables are the entire customer data system.

**Kafka is the nervous system.** All three channel intake handlers write to `fte.tickets.incoming`. The `UnifiedMessageProcessor` worker reads from this single topic and fans out to the agent. Dead-letter queue at `fte.dlq`.

**Channel identity is unified at the customer level.** Email address is primary key for Gmail/Web Form. Phone number maps to `customer_identifiers` table with `identifier_type='whatsapp'`. Cross-channel history is fetched by `customer_id` across all conversations.

**Tool execution order is enforced by the system prompt:**
`create_ticket` → `get_customer_history` → `search_knowledge_base` → `send_response`
The agent MUST call `send_response` as the final action (never respond directly).

**Web Support Form is a required deliverable (10/100 points).** It is a standalone, embeddable React component — NOT a full website. `SupportForm.jsx` posts to `/support/submit` and polls `/support/ticket/{id}` for status.

**Hard escalation rules (non-negotiable):**
- Any pricing question → escalate (`pricing_inquiry`)
- Any refund request → escalate (`refund_request`)
- Mentions of "lawyer", "legal", "sue" → escalate
- Sentiment score < 0.3 → escalate
- 2 failed knowledge base searches → escalate

---

## Scoring Breakdown (100 pts)

| Category | Pts | Key Requirements |
|---|---|---|
| Incubation Quality | 10 | Discovery log, multi-channel patterns found |
| Agent Implementation | 10 | All tools work, channel-aware responses, error handling |
| **Web Support Form** | **10** | **React/Next.js, validation, submission, status check** |
| Channel Integrations | 10 | Gmail + WhatsApp handlers, webhook validation |
| Database & Kafka | 5 | Schema, channel tracking, event streaming |
| Kubernetes | 5 | Manifests, scaling, health checks |
| 24/7 Readiness | 10 | Survives pod restarts, no SPOF |
| Cross-Channel Continuity | 10 | Customer identified across channels, history preserved |
| Monitoring | 5 | Channel-specific metrics, alerts |
| Customer Experience | 10 | Channel-appropriate responses, proper escalation |
| Documentation | 5 | Deployment guide, API docs, form integration guide |
| Creative Solutions | 5 | Novel approaches |
| Evolution Demonstration | 5 | Clear incubation → specialization progression |
