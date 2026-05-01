---
title: "Incubation to Production"
sno: 03
category: evolution
status: complete
---

# 03 — Incubation to Production

## The Agent Maturity Model

This project follows a two-stage evolution model. The same agent grows
from an exploratory prototype into a hardened production system.

```
STAGE 1 — INCUBATION                STAGE 2 — SPECIALIZATION
─────────────────────────           ────────────────────────────────
Tool:    Claude Code (General)      Tool:    OpenAI Agents SDK (Custom)
Role:    Explore + Discover         Role:    Run 24/7 Autonomously
Memory:  Conversation + Files       Memory:  PostgreSQL (persistent)
Scale:   1 user (developer)         Scale:   Thousands of customers
Run:     Interactive / On-demand    Run:     Kubernetes — always on
Error:   Ask for clarification      Error:   Log + Escalate gracefully
Testing: Manual prompts             Testing: pytest 104/104 + Locust 24h
```

> Claude Code doesn't get replaced. It becomes the factory that builds
> the Custom Agent — writing the SDK code, FastAPI endpoints, K8s manifests,
> and all production infrastructure.

---

## What Incubation Discovered

Running 64 edge-case tickets (email=23, whatsapp=21, web_form=20) through
the prototype revealed 11 critical requirements that weren't obvious upfront:

```yaml
discovery_01:
  finding:   Knowledge base threshold matters — similarity < 0.3 = wrong answer
  action:    Set explicit threshold; escalate if no result above it

discovery_02:
  finding:   Pricing questions ALWAYS need human — even vague hints
  action:    Hard keyword-based escalation before KB search

discovery_03:
  finding:   WhatsApp users write 10-15 words max; email users write paragraphs
  action:    Channel-aware formatter with strict length limits

discovery_04:
  finding:   Same customer contacts via email AND WhatsApp — needs unified identity
  action:    customer_identifiers table; phone → customer_id lookup

discovery_05:
  finding:   Angry customer + KB result = agent should still escalate
  action:    Sentiment check BEFORE KB search — escalate if score < 0.3

discovery_06:
  finding:   Tool order matters — ticket must exist before response is sent
  action:    Enforced order in system prompt (create → history → KB → respond)

discovery_07:
  finding:   "Slack integration" question → KB miss → false knowledge_gap
  action:    Two-search rule: retry with broader query before escalating

discovery_08:
  finding:   Developer/API questions need special handling
  action:    Explicit rule — webhook/SDK/API questions → search developer docs

discovery_09:
  finding:   WhatsApp reply > 300 chars = bad UX, but some answers need detail
  action:    Soft 300-char target; send second message if essential

discovery_10:
  finding:   Cross-channel history changes the tone — returning customer != new one
  action:    get_customer_history always called; prompt acknowledges prior contact

discovery_11:
  finding:   Refund requests must never be partially handled — full escalation
  action:    Refund keyword → immediate escalate, no KB search attempted
```

---

## The Transition: MCP Tools → Production Tools

Every MCP tool was rewritten with production-grade patterns:

| Aspect | MCP (Incubation) | OpenAI SDK (Production) |
|---|---|---|
| Input validation | None — plain strings | Pydantic `BaseModel` — rejects bad input |
| Database | SQLite in-memory | asyncpg connection pool → PostgreSQL 16 |
| Knowledge search | String matching | pgvector cosine similarity (1536-dim) |
| Error handling | Crashes / raises | Try/except → graceful fallback message |
| Channel routing | Not applicable | Routes reply to Gmail / Twilio / DB |
| Logging | `print()` | Structured logging → Kafka `fte.metrics` |
| Cost | Unconstrained | Embedding cache + sentiment fast-path |

---

## Prototype Results (Incubation Evidence)

```yaml
prototype_run:
  tickets_tested: 55
  tickets_passed: 55
  accuracy:       100%
  escalation_rate: 18.2%   (matches spec target of <20%)
  tool_calls_per_ticket: 4-6
  edge_cases_handled:
    - empty message         → ask for clarification
    - pricing question      → escalate (pricing_inquiry)
    - angry customer        → escalate (negative_sentiment)
    - cross-channel return  → acknowledge prior contact
    - 2 KB misses           → escalate (knowledge_gap)
    - legal threat          → escalate (legal_threat)
```

---

## Spec Documents Produced

```yaml
specs/discovery-log.md:
  entries: 11
  covers:  all channel patterns, edge cases, escalation rules

specs/customer-success-fte-spec.md:
  sections: [channels, tools, escalation, guardrails, performance]
  format:   crystallized requirements — production team could build from this

specs/skills-manifest.md:
  skills:
    - Knowledge Retrieval    (search_knowledge_base)
    - Sentiment Analysis     (analyze_sentiment)
    - Escalation Decision    (escalate_to_human)
    - Channel Adaptation     (format_for_channel)
    - Customer Identification (resolve_customer + customer_identifiers)

specs/transition-checklist.md:
  sections: 6
  covers:   discovered requirements, working prompts, edge cases,
            response patterns, escalation rules, performance baseline
```

---

## What Changed in Production That Wasn't in Prototype

Three production bugs discovered only under real channel load:

```yaml
bug_found_live:
  - name:    Submit endpoint blocked for 88 seconds
    root:    await handle_ticket() called inline before HTTP response returned
    fix:     asyncio.create_task() — returns ticket_id in 17ms, agent runs in background

  - name:    Twilio 5-second timeout violated
    root:    WhatsApp webhook awaited agent before returning TwiML to Twilio
    fix:     asyncio.create_task() — TwiML returned immediately (<100ms)

  - name:    Google Pub/Sub 20-second ack deadline violated
    root:    Gmail webhook awaited agent before returning 204 to Google
    fix:     asyncio.create_task() — 204 returned immediately (<100ms)
```

All three share the same root cause: **blocking async in webhook handlers**.
The fix is always the same: fire-and-forget via `asyncio.create_task()`.

---

> Next → [04-channel-integrations.md](04-channel-integrations.md)
