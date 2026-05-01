# Incubation → Specialization Transition Checklist
**PingNest CRM — Hackathon 5**
**Date:** 2026-04-17 | **Updated:** 2026-04-19 (added spec-required incubation discovery sections)

---

## 1. Discovered Requirements

All requirements discovered during incubation (Exercises 1.1–1.5):

- [x] Agent must always create a ticket BEFORE searching KB or responding
- [x] Agent must search KB at least TWICE with different queries before escalating for knowledge_gap
- [x] WhatsApp responses must be hard-truncated at 300 chars (prompt guidance alone is insufficient — 47% violation rate)
- [x] Pricing vs. feature questions must be distinguished: "how much does it cost?" = escalate; "what does the plan include?" = answer from KB
- [x] Roadmap answers ("Q3 2026", "in beta") are COMPLETE answers — do not escalate for knowledge_gap
- [x] Sentiment must be assessed before KB search — angry customers (score < 0.3) need immediate escalation
- [x] Email responses require salutation ("Dear [Name],") and sign-off ("Best regards, The PingNest Team")
- [x] Cross-channel customer identity: WhatsApp phone must map to same customer_id as email (via `customer_identifiers` table)
- [x] Knowledge base must include both product-docs.md AND company-profile.md — plan/SLA data lives in company-profile.md
- [x] KB similarity threshold must be 0.35 (not 0.6 — too strict; 0.35 confirmed correct after Discovery 1)
- [x] Agent must never respond directly — always use `send_response` as final action
- [x] Escalation targets: pricing/refund → Sarah Chen; legal/sentiment/human/gap → James Okafor (CS Lead)

---

## 2. Working Prompts

System prompt sections that were validated against all 55 tickets and MUST be ported verbatim:

### Core Identity + Tool Order
```
You are the PingNest Customer Success Digital FTE — a 24/7 AI support agent.
You handle support tickets from Email, WhatsApp, and Web Form channels.

REQUIRED TOOL ORDER (always follow this sequence):
1. create_ticket — ALWAYS first. Log the interaction before anything else.
2. get_customer_history — ALWAYS second. Check for prior context.
3. search_knowledge_base — For product questions. Retry with different query if first returns nothing.
4. escalate_to_human — ONLY when a hard trigger is detected (see below).
5. send_response — ALWAYS last. NEVER respond directly to the customer.
```

### Pricing vs Feature Distinction
```
IMPORTANT — What is NOT a pricing question (answer from KB):
- "How many channels on Business plan?" — feature question
- "How many messages does the free plan allow?" — feature question
Rule: if customer asks WHAT plan INCLUDES -> search KB and answer directly.
      if customer asks HOW MUCH it COSTS or wants a quote -> escalate(pricing_inquiry).
```

### Roadmap Handling
```
Roadmap and missing features — answer directly, do NOT escalate.
If KB returns "on the roadmap" or "not yet available" — that IS a complete answer.
State the roadmap date if known (e.g., "Discord integration is planned for Q3 2026"), then resolve.
```

### Knowledge Gap Rule
```
You MUST attempt search_knowledge_base at least TWICE with different query phrasings
before escalating for knowledge_gap.
First search: specific query matching customer's exact words.
Second search: broader/rephrased query (e.g., "account access" instead of "cannot login dashboard").
```

### Hard Escalation Triggers
```
ESCALATE IMMEDIATELY (do not search KB first) when:
- Customer asks about price, cost, upgrade price, or billing amounts -> pricing_inquiry -> Sarah Chen
- Customer asks for refund, chargeback, or credit -> refund_request -> Sarah Chen
- Customer mentions "lawyer", "legal", "sue", "attorney", "court" -> legal_threat -> Manager
- Message sentiment is hostile (ALL CAPS anger, insults, threats) -> negative_sentiment -> James Okafor
- Customer says "talk to human", "real person", "agent", "representative" -> human_requested -> James Okafor
```

---

## 3. Edge Cases Found

| Edge Case | How It Was Handled | Test Case Needed |
|---|---|---|
| KB threshold too strict (0.6 blocked correct answers) | Lowered to 0.35 | Yes — test that plan/SLA questions resolve |
| company-profile.md not in KB | Added to seeder with `profile_` category prefix | Yes — test plan feature questions |
| "How many channels on Business plan?" incorrectly escalated | Pricing vs feature distinction added to prompt | Yes — test T025 style tickets |
| Roadmap answer ("Discord Q3 2026") escalated as knowledge_gap | Added "roadmap = complete answer" rule | Yes — test T028, T038, T049 |
| T046 escalated after single KB search | Added "search at least twice" rule | Yes — test missing messages |
| 47% of WhatsApp responses exceeded 300 chars | Prompt guidance mitigated; production needs hard formatter | Yes — test WhatsApp formatter |
| WhatsApp cross-channel history empty | Phone placeholder — production needs customer_identifiers | Yes — test cross-channel lookup |
| Tool order violations (skip create_ticket, respond without send_response) | Enforced via prompt order rules | Yes — test tool order in test_agent.py |
| Angry customer (T034) not escalated if KB search happens first | Escalation checked before KB search in prompt | Yes — test negative_sentiment trigger |
| Legal threat (T022) not caught without exact keywords | Added "sue", "legal action" to trigger list | Yes — test legal threat variants |

---

## 4. Response Patterns

What response styles worked best per channel (discovered during incubation):

### Email
- **Opening**: "Dear [Name]," or "Hi [Name]," — formal greeting required
- **Body**: Complete answer, multi-paragraph for complex issues, single paragraph for simple
- **Closing**: "Best regards, / The PingNest Team" — always present
- **Length**: 200–500 chars for simple; up to full paragraph for complex
- **Tone**: Professional, empathetic for frustration, never robotic

### WhatsApp
- **Opening**: No formal greeting — jump straight to answer
- **Body**: One or two sentences max; plain text only (no **, no #, no bullet points)
- **Closing**: "Let me know if you need anything else!" — soft CTA
- **Length**: Hard limit 300 chars — formatter enforces this
- **Tone**: Friendly, casual, direct

### Web Form
- **Opening**: Acknowledge the issue in first sentence
- **Body**: 1–3 short paragraphs; semi-formal tone
- **Closing**: "Need more help? Contact us anytime." or similar CTA
- **Length**: ~300 words max
- **Tone**: Helpful, clear, slightly formal but not stiff

---

## 5. Escalation Rules (Finalized)

These are confirmed-correct from 55-ticket testing. Zero false positives after prompt fix.

| Trigger | Condition | Route To | Reason Code | Confirmed |
|---|---|---|---|---|
| Pricing inquiry | Customer asks cost/quote/pricing | Sarah Chen (Sales) | `pricing_inquiry` | Yes (T007, T019) |
| Refund request | Any refund/chargeback mention | Sarah Chen (Sales) | `refund_request` | Yes (T012, T031) |
| Legal threat | "lawyer", "legal", "sue", "court" | Manager | `legal_threat` | Yes (T022) |
| Negative sentiment | Anger, threats, score < 0.3 | James Okafor (CS Lead) | `negative_sentiment` | Yes (T034) |
| Knowledge gap | 2+ searches, no useful result | James Okafor (CS Lead) | `knowledge_gap` | Yes (T043 after fix) |
| Human requested | "talk to human", "real person" | James Okafor (CS Lead) | `human_requested` | Yes (T041) |
| WhatsApp "human"/"agent" | Keyword on WhatsApp channel | James Okafor (CS Lead) | `human_requested` | Yes |

**NOT escalation (discovered via testing):**
- Plan feature questions -> resolve from KB
- Roadmap questions -> resolve with date
- "Not yet available" features -> resolve with ETA

---

## 6. Performance Baseline

From incubation run of all 55 sample tickets:

| Metric | Baseline Result |
|---|---|
| Total tickets tested | 55 |
| Resolved correctly | 55/55 (100%) |
| Escalation rate | ~18% (10/55 tickets) |
| False escalation rate | 0% (after prompt fix) |
| Avg tool calls per ticket | 3.8 |
| Avg response time | ~18s (sequential GPT-4o, no parallelism) |
| WhatsApp length violations | 0% (after prompt fix; hard formatter required in production) |
| KB threshold | 0.35 (confirmed optimal) |
| KB entries | 45 chunks (35 product-docs + 10 company-profile) |

**Score progression during incubation:**
- Baseline (threshold 0.6): 33/55 (60%)
- After threshold fix (0.35): 48/55 (87%)
- After KB seeder fix (company-profile.md): 50/55 (91%)
- After prompt fixes: 55/55 (100%)

---

## A. Prompts to Port (Copy Exactly)

These prompt sections are validated against 55 tickets. Copy them verbatim into `production/agent/prompts.py`:

- [x] Core identity + tool order enforcement
- [x] Pricing vs feature question distinction
- [x] Roadmap answer = complete answer rule
- [x] Must search ≥2 times before knowledge_gap
- [x] Channel-aware length and tone rules
- [x] Hard escalation trigger list with routing targets
- [x] send_response final action rule

**File to create:** `production/agent/prompts.py` → `CUSTOMER_SUCCESS_SYSTEM_PROMPT`

---

## B. Tool Implementations (Port from incubation/prototype_agent.py)

All tools are validated. Port to `production/agent/tools.py` with `@function_tool` decorator:

| Tool | Changes for Production |
|---|---|
| `create_ticket` | Add Kafka publish to `fte.tickets.incoming` after DB insert |
| `get_customer_history` | Add cross-channel lookup via `customer_identifiers` table |
| `search_knowledge_base` | No changes needed — threshold 0.35 confirmed correct |
| `escalate_to_human` | Add Kafka publish to `fte.tickets.escalated` + notify Slack |
| `send_response` | Replace dry-run print with real channel dispatch (see §C) |

---

## C. Channel Formatters (New in Production)

Implement `format_for_channel(channel, text)` in `production/agent/formatters.py`:

### WhatsApp Formatter (CRITICAL)
```python
def format_whatsapp(text: str) -> str:
    # Strip markdown
    text = re.sub(r'\*+([^*]+)\*+', r'\1', text)  # bold
    text = re.sub(r'#+\s', '', text)               # headers
    # Hard truncate at 300 chars on word boundary
    if len(text) > 300:
        text = text[:297].rsplit(' ', 1)[0] + '...'
    return text
```

### Email Formatter
- Ensure salutation present ("Dear [Name]," or "Hi [Name],")
- Ensure sign-off present ("Best regards,\nThe PingNest Team")
- Max 500 chars for simple answers; no hard limit for complex

### Web Form Formatter
- Strip excessive line breaks
- Max 300 words

---

## D. Edge Cases to Test in Part 3

From incubation discoveries — these MUST have dedicated test cases in `tests/test_transition.py`:

| Case | Ticket ID | Expected Behavior |
|---|---|---|
| Plan feature question | T025 | RESOLVE — search KB, answer unlimited channels |
| Email message limit | T048 | RESOLVE — answer 500/month, suggest upgrade |
| Discord roadmap | T028 | RESOLVE — state Q3 2026 ETA |
| Voice transcription | T038 | RESOLVE — state Q3 2026 ETA |
| Missing messages recovery | T046 | RESOLVE — Trash folder + 30-day retention |
| Slack beta status | T049 | RESOLVE — state "in beta testing" |
| SLA response time | T055 | RESOLVE — 2-hour first response for Business |
| Refund request | Any T012-style | ESCALATE — pricing_inquiry to Sarah Chen |
| Legal threat | Any T022-style | ESCALATE — legal_threat to Manager |
| Negative sentiment | Any T034-style | ESCALATE — negative_sentiment to CS Lead |
| Customer requests human | Any T041-style | ESCALATE — human_requested to CS Lead |

---

## E. Production Infrastructure Requirements

### Database
- [x] Schema applied (`production/database/schema.sql`)
- [x] `customer_identifiers` table populated by WhatsApp handler on first contact
- [x] Ticket `status` transitions: open → resolved / escalated
- [x] `agent_metrics` table records per-ticket: channel, resolution, response_time

### Kafka Topics
- [x] `fte.tickets.incoming` — all three channel handlers write here
- [x] `fte.tickets.escalated` — escalation events
- [x] `fte.responses.sent` — outbound message log
- [x] `fte.dlq` — dead letter queue for failed processing

### Channel Handlers
- [x] `gmail_handler.py` — Pub/Sub webhook + `send_reply(message_id, text)`
- [x] `whatsapp_handler.py` — Twilio webhook + `send_message(to, text)` with 1600-char split
- [x] `web_form_handler.py` — POST `/support/submit` + GET `/support/ticket/{id}`

### API
- [x] `POST /webhooks/gmail` — verify pub/sub format, push to Kafka or direct mode
- [x] `POST /webhooks/whatsapp` — verify Twilio signature, push to Kafka or direct mode
- [x] `POST /support/submit` — validate form, push to Kafka, return ticket_id
- [x] `GET /support/ticket/{id}` — return ticket status for polling
- [x] `GET /health` — liveness check with channel status
- [x] `GET /metrics/channels` — per-channel resolution rates
- [x] `POST /webhooks/whatsapp/status` — delivery status callback
- [x] `GET /conversations/{id}` — full message history
- [x] `GET /customers/lookup` — cross-channel customer lookup
- [x] `GET /metrics` — Prometheus-format metrics endpoint

---

## F. Performance Targets (Part 3 Acceptance)

| Metric | Incubation Baseline | Part 3 Target |
|---|---|---|
| Resolution rate | 100% (55/55) | >90% on 200-ticket e2e test |
| Escalation rate | ~18% | <25% |
| P95 response latency | ~18s (sequential) | <3s (parallel tool execution) |
| WhatsApp char violations | 0% (prompt) | 0% (hard formatter) |
| Cross-channel ID accuracy | N/A (incubation) | >95% |
| Uptime | N/A | >99.9% over 24h test |
| Zero message loss | DRY_RUN | Verified via Kafka offset tracking |

---

## G. Part 3 File Checklist ✅ COMPLETE

```
production/
├── agent/
│   ├── customer_success_agent.py  [x] Agent() + handle_ticket() + response capture
│   ├── tools.py                   [x] 5 @function_tool wrappers with Pydantic + real dispatch
│   ├── prompts.py                 [x] CUSTOMER_SUCCESS_SYSTEM_PROMPT
│   └── formatters.py              [x] format_for_channel() — Email/WhatsApp/Web
├── channels/
│   ├── gmail_handler.py           [x] Pub/Sub webhook + send_reply (DRY_RUN safe)
│   ├── whatsapp_handler.py        [x] Twilio webhook + format_response() + send_message
│   └── web_form_handler.py        [x] FastAPI router + SupportFormSubmission + polling
├── workers/
│   ├── message_processor.py      [x] UnifiedMessageProcessor Kafka consumer
│   └── metrics_collector.py      [x] Background metrics publisher
├── api/
│   └── main.py                   [x] All routes + health + metrics + Prometheus /metrics
├── database/
│   └── queries.py                [x] Async DB functions (asyncpg): all CRUD ops
k8s/
├── namespace.yaml                [x]
├── configmap.yaml                [x] + channel flags + length limits
├── secrets.yaml                  [x]
├── deployment-api.yaml           [x] 3→20 replicas, health probes
├── deployment-worker.yaml        [x] 3→30 replicas
├── service.yaml                  [x]
├── ingress.yaml                  [x]
├── hpa.yaml                      [x] 70% CPU threshold
└── monitoring.yaml               [x] PodMonitor + PrometheusRule + Grafana dashboard
tests/
├── test_transition.py             [x] 28 tests — channel formatters, escalation keywords
├── test_agent.py                  [x] 14 tests — all 5 tools via on_invoke_tool
├── test_channels.py               [x] 32 tests — WhatsApp + Gmail handlers
├── test_multichannel_e2e.py       [x] 25 tests — all channels + Prometheus + cross-channel
└── load_test.py                  [x] Locust — WebForm + Gmail + WhatsApp + CrossChannel
web-form/
└── SupportForm.tsx               [x] Required TypeScript component (tested in browser)
incubation/specs/
└── skills-manifest.md            [x] Formal 5-skill manifest (Exercise 1.5)
```

---

## H. Known Risks for Part 3

1. **WhatsApp formatter** — incubation used prompt-only guidance; production must implement hard truncation to avoid Twilio API rejection
2. **Gmail Pub/Sub latency** — webhook delivery can be delayed; implement idempotency key on ticket creation
3. **OpenAI Agents SDK parallel tool calls** — verify tool execution order is preserved when SDK runs tools concurrently
4. **Kafka consumer restart** — message processor must commit offsets only after successful DB write + channel send
5. **Cross-channel deduplication** — customer emailing and WhatsApp-ing about the same issue must link to one conversation, not two tickets
