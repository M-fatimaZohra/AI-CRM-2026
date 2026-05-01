---
title: "Pre-Test Validation & Engineering Log"
sno: 16
category: evidence
status: complete
---

# 16 — Pre-Test Validation & Engineering Log

The 24-hour hardening test was run only after passing three prior validation phases.
This document captures those phases — including the 28 bugs found and fixed, the
Locust load test numbers, and the live channel confirmations from 2026-04-29/30.

---

## Test Phases Overview

```yaml
phases:
  phase_1:
    name:    pytest unit + integration suite
    date:    2026-04-29
    result:  104/104 PASS

  phase_2:
    name:    Locust load test
    date:    2026-04-29
    config:  10 users, 2-minute run, DRY_RUN=true
    result:  0/123 failures — 0% error rate

  phase_3:
    name:    Live channel end-to-end tests
    date:    2026-04-29 and 2026-04-30
    result:  All 3 channels confirmed live

  phase_4:
    name:    24-hour hardening test
    date:    2026-04-30 17:40 → 2026-05-01 17:40 UTC
    result:  All 13 spec metrics PASS  (see Docs/10)
```

---

## Phase 1 — pytest Test Suite (104/104)

```yaml
test_files:
  tests/test_transition.py:
    count:   30 tests
    covers:  Channel formatters, Pydantic schemas, escalation keywords

  tests/test_agent.py:
    count:   19 tests
    covers:  All 5 tools via on_invoke_tool, tool order enforcement

  tests/test_channels.py:
    count:   30 tests
    covers:  WhatsApp + Gmail handlers, webhook signature validation

  tests/test_multichannel_e2e.py:
    count:   25 tests
    covers:  All 3 channels, status webhook, customer lookup, cross-channel, Prometheus

  total:    104/104  ✅

run_command: uv run pytest tests/ -v --basetemp=D:/pytest_tmp
```

---

## Phase 2 — Locust Load Test (0/123 failures)

### Endpoint Performance

| Endpoint | Requests | Failures | P50 | P95 | Spec Target |
|---|---|---|---|---|---|
| POST /support/submit | 22 | 0 | **17ms** | **120ms** | < 3,000ms ✅ |
| POST /support/submit [cross-channel] | 1 | 0 | 13ms | 13ms | < 3,000ms ✅ |
| POST /support/submit [invalid] | 6 | 0 | 15ms | 22ms | 422 fast ✅ |
| POST /webhooks/gmail | 6 | 0 | 290ms | 1,100ms | < 3,000ms ✅ |
| POST /webhooks/whatsapp | 2 | 0 | 1,100ms | 1,100ms | < 3,000ms ✅ |
| POST /webhooks/whatsapp/status | 6 | 0 | 48ms | 61ms | < 3,000ms ✅ |
| GET /support/ticket/{id} | 66 | 0 | 14ms | 50ms | < 3,000ms ✅ |
| GET /health | 8 | 0 | 12ms | 20ms | < 3,000ms ✅ |
| GET /metrics | 4 | 0 | 100ms | 230ms | < 3,000ms ✅ |
| GET /metrics/channels | 1 | 0 | 16ms | 16ms | < 3,000ms ✅ |
| GET /customers/lookup | 1 | 0 | 34ms | 34ms | < 3,000ms ✅ |
| **Aggregated** | **123** | **0** | **15ms** | **240ms** | **✅** |

### Before vs After Async Fix

```yaml
async_fix_impact:
  submit_p50:
    before: 88,000 ms
    after:  17 ms
    improvement: 5176×

  submit_p95:
    before: 90,000 ms
    after:  120 ms
    improvement: 750×

  requests_per_2min:
    before: 36
    after:  123
    improvement: 3.4× throughput

  failures: 0  (unchanged)
```

---

## Phase 3 — Live Channel Confirmation

```yaml
live_channel_tests:
  whatsapp:
    date:     2026-04-30
    result:   PASS
    evidence: Reply HTTP 201; Twilio callbacks status=sent→delivered→read

  gmail:
    date:     2026-04-30
    result:   PASS
    evidence: Real Pub/Sub push from 74.125.208.x (Google IP); agent processed; reply sent

  kafka:
    date:     2026-04-30
    result:   PASS
    evidence:
      fte.tickets.incoming:  37 messages / 45 KB
      fte.metrics:           3,119 messages / 1 MB

  web_form:
    date:     2026-04-29
    result:   PASS
    evidence: 715+ submissions in 12h live test; P95 submit = 11.6ms
```

---

## 28 Bugs Fixed Before Production

Every bug below was caught and fixed before the 24-hour test ran:

| # | Bug | File | Fix |
|---|---|---|---|
| 1 | Zookeeper `ruok` healthcheck unsupported | `docker-compose.yml` | Changed to `echo srvr` |
| 2 | `uv sync` failed — no Python package dir | `pyproject.toml` | Fixed package structure |
| 3 | `seed_knowledge_base.py` used non-existent `source` column | seeder | Fixed column names |
| 4 | `mcp_server.py` used wrong column names | `mcp_server.py` | Fixed to match schema |
| 5 | Windows cp1252 UnicodeEncodeError on `─` char | `prototype_agent.py` | UTF-8 encoding |
| 6 | `Max turns (10) exceeded` on T001 | `prototype_agent.py` | Raised to 20 |
| 7 | Angry customers not escalated (T009/T031) | system prompt | Escalate before KB search |
| 8 | T043: webhook knowledge_gap missed | system prompt | Added developer/API rule |
| 9 | T049: Slack regression from "search twice" rule | system prompt | Only retry if no first result |
| 10 | Output path doubled `incubation/incubation/` | `prototype_agent.py` | Absolute path check |
| 11 | `pydantic[email]` not installed | `pyproject.toml` | `uv add "pydantic[email]"` |
| 12 | `load_dotenv` placed after imports | `main.py` | Moved to top |
| 13 | 5 stale uvicorn processes on port 8000 | server startup | Kill all python, restart clean |
| 14 | Wrong `.env` directory | server startup | Start from project root |
| 15 | ContextVar approach failed for response capture | `tools.py` | Shared dict + inherited token |
| 16 | GET endpoint returned DB row without response_text | `web_form_handler.py` | Memory store checked first |
| 17 | WatchFiles not picking up file changes | uvicorn | Full server restart required |
| 18 | Worker pods CrashLoopBackOff | `docker-compose.yml` | `KAFKA_ADVERTISED_LISTENERS` → `host.docker.internal:9092` |
| 19 | `copyreg._slotnames()` deadlock in pytest | `test_multichannel_e2e.py` | Pre-import `production.api.main` |
| 20 | `queries._get()` hung (TCP connect to Postgres) | `test_multichannel_e2e.py` | `side_effect=Exception` in autouse fixture |
| 21 | Test output frozen at 51/104 | C: disk 100% full | Freed 10GB (npm + uv cache) |
| 22 | `max_turns=20` allowed runaway agent loops | `customer_success_agent.py` | Lowered to 10 |
| 23 | No embedding cache — same query re-embedded per customer | `tools.py` | In-process dict cache, max 500 entries |
| 24 | `analyze_sentiment` called LLM for obviously hostile msgs | `tools.py` | Keyword fast-path for score ≤ 0.10 |
| 25 | `load_dotenv()` loaded wrong `.env` (CWD-relative) | `main.py` | Explicit `Path(__file__).parent.parent.parent / ".env"` |
| 26 | `/support/submit` blocked HTTP for 88s (spec violation) | `web_form_handler.py` | `asyncio.create_task()` — agent in background |
| 27 | Gmail webhook fallback was synchronous | `main.py` | `asyncio.create_task()` for fallback path |
| 28 | WhatsApp webhook blocked before returning TwiML | `main.py` | `asyncio.create_task()` for agent call |

---

## Cost Optimizations Applied

```yaml
cost_optimizations:
  max_turns_reduction:
    file:   production/agent/customer_success_agent.py
    change: max_turns 20 → 10
    effect: Halves worst-case OpenAI API calls per ticket

  embedding_cache:
    file:   production/agent/tools.py
    change: In-process dict cache, 500 entries max (FIFO eviction)
    effect: Repeated KB queries cost 1 embedding call instead of N

  sentiment_fast_path:
    file:   production/agent/tools.py
    change: Keyword detection for score ≤ 0.10 (profanity, ALL-CAPS patterns)
    effect: Skips LLM call for obviously hostile messages
```

---

## Spec Compliance (Final)

```yaml
spec_requirements:
  web_form_react_nextjs:        ✅  src/web-form/pingnest-support/
  gmail_webhook_handler:        ✅  production/channels/gmail_handler.py
  whatsapp_webhook_handler:     ✅  production/channels/whatsapp_handler.py
  5_mcp_tools_incubation:       ✅  src/agent/mcp_server.py  (all 5 tested)
  5_function_tools_production:  ✅  production/agent/tools.py  (19 unit tests)
  postgresql_schema:            ✅  production/database/schema.sql  (7 tables)
  kafka_event_streaming:        ✅  production/kafka_client.py  (4 topics)
  kubernetes_manifests:         ✅  k8s/  (9 manifests)
  prometheus_metrics:           ✅  /metrics endpoint  (counters + P95 gauges)
  async_submit_returns_fast:    ✅  P95 = 120ms  (was 90,000ms before fix)
  p95_under_3s_all_channels:    ✅  Aggregated P95 = 240ms
  discovery_log_10_entries:     ✅  src/agent/specs/discovery-log.md  (11 entries)
  skills_manifest:              ✅  src/agent/specs/skills-manifest.md
  transition_checklist:         ✅  src/agent/specs/transition-checklist.md
```

---

> ← Back to [00-contents.md](00-contents.md)
