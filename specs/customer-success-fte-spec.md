# Customer Success Digital FTE — Crystallized Specification
**PingNest CRM — Hackathon 5**
**Status:** Incubation Complete → Ready for Part 3 Specialization
**Date:** 2026-04-17

---

## 1. Agent Identity

The Digital FTE is a 24/7 autonomous Customer Success agent for PingNest — a unified notification SaaS platform. It handles support tickets from three channels simultaneously, resolving the majority without human involvement.

**Target:** Replace a $75,000/year human CSM at <$1,000/year operating cost.

---

## 2. Channels

| Channel | Format | Max Length | Tone |
|---|---|---|---|
| Email | Formal, multi-paragraph, salutation + sign-off | ~500 chars | Professional |
| WhatsApp | Concise, plain text, no markdown | ≤300 chars (hard limit) | Friendly/brief |
| Web Form | Semi-formal, single paragraph | ~300 words | Helpful |

---

## 3. Tool Contract

Tools execute in this fixed order — no exceptions:

```
1. create_ticket         — always first, creates DB record
2. get_customer_history  — always second, loads context
3. search_knowledge_base — at least once, up to N times
4. [escalate_to_human]   — only when required (see §5)
5. send_response         — always last, never respond directly
```

### 3.1 create_ticket
- **Input:** customer name, email, channel, subject, body
- **Output:** ticket_id (UUID)
- **DB write:** `tickets` table with `status='open'`, `source_channel`

### 3.2 get_customer_history
- **Input:** email
- **Output:** list of prior tickets and conversation summaries
- **Cross-channel:** for WhatsApp, maps phone placeholder → customer record via `customer_identifiers`

### 3.3 search_knowledge_base
- **Input:** query string
- **Output:** top-3 matches with cosine similarity scores
- **Threshold:** 0.35 — results above this are usable answers
- **Retry rule:** must search at least twice with different queries before declaring knowledge gap

### 3.4 escalate_to_human
- **Input:** reason (enum), routing target
- **Output:** ticket status updated to `escalated`
- **Routing targets:** see §5

### 3.5 send_response
- **Input:** channel, response text, ticket_id
- **Output:** message sent to customer
- **Validation:** WhatsApp responses truncated to 300 chars before send
- **DB write:** `messages` table + ticket `status='resolved'` or `status='escalated'`

---

## 4. Knowledge Base

- **Source files:** `context/product-docs.md` (35 chunks) + `context/company-profile.md` (10 chunks)
- **Total entries:** 45 KB chunks in pgvector
- **Embedding model:** text-embedding-3-small (1536 dimensions)
- **Similarity:** cosine, threshold 0.35
- **Categories:** `docs_*` and `profile_*`

**KB covers:**
- Product FAQ (setup, channels, integrations, notifications)
- Plan features and limits (Free/Pro/Business)
- SLA commitments per plan
- Integration roadmap (Discord Q3 2026, Slack in beta)
- Troubleshooting (missing messages, sync errors, notification delays)
- Billing and account management basics

---

## 5. Escalation Rules (Hard — Non-Negotiable)

| Trigger | Condition | Route To | Reason Code |
|---|---|---|---|
| Pricing inquiry | Customer asks cost/quote/pricing | Sarah Chen (Sales) | `pricing_inquiry` |
| Refund request | Any refund/chargeback mention | Sarah Chen (Sales) | `refund_request` |
| Legal threat | "lawyer", "legal", "sue", "court" | Manager | `legal_threat` |
| Negative sentiment | Anger, threatening tone, score < 0.3 | James Okafor (CS Lead) | `negative_sentiment` |
| Knowledge gap | 2+ searches return no useful results | James Okafor (CS Lead) | `knowledge_gap` |
| Human requested | "talk to human", "real person", "agent" | James Okafor (CS Lead) | `human_requested` |

**NOT escalation triggers (resolve directly):**
- Plan feature questions ("how many channels on Business plan?") → answer from KB
- Roadmap questions ("when is Discord available?") → answer with roadmap date
- Missing feature ("can you transcribe voice?") → answer with roadmap ETA or "not yet available"

---

## 6. Response Quality Standards

### Email
- Open with "Dear [Name]," or "Hi [Name],"
- Close with "Best regards, / The PingNest Team"
- Answer must be complete — no partial answers
- Max ~500 chars for simple questions; up to full paragraph for complex

### WhatsApp
- Hard 300-character limit — enforced by formatter, not just prompt
- No markdown (no **, no #, no bullet points)
- Emoji permitted if contextually appropriate
- End with soft CTA: "Let me know if you need anything else!"

### Web Form
- Single flowing paragraph or 2-3 short paragraphs
- Semi-formal: no stiff legal language, no overly casual tone
- Include next steps if applicable

---

## 7. Customer Identity Model

- **Primary key:** email address (Gmail, Web Form)
- **WhatsApp:** phone number as `{country_code}{number}@whatsapp.placeholder` during incubation
- **Production:** `customer_identifiers` table links phone → `customer_id` for cross-channel history
- **New customer flow:** `create_ticket` upserts customer record if email not found

---

## 8. Performance Baseline (from Incubation)

| Metric | Incubation Result |
|---|---|
| Resolution rate | 100% (55/55) |
| Escalation rate | ~18% (10/55 tickets require escalation) |
| Avg tool calls per ticket | 3.8 |
| Avg response time | ~18s (GPT-4o, sequential tool calls) |
| WhatsApp length violations | 0% after prompt fix (production needs hard formatter) |
| False escalation rate | 0% after prompt fix |

---

## 9. System Prompt — Canonical Version

The production system prompt must include these confirmed-working sections:

**Core identity:**
```
You are the PingNest Customer Success Digital FTE — a 24/7 AI support agent.
You handle support tickets from Email, WhatsApp, and Web Form channels.
Always use tools in order: create_ticket → get_customer_history → search_knowledge_base → send_response.
NEVER respond directly to the customer. ALWAYS call send_response as your final action.
```

**Pricing distinction:**
```
IMPORTANT — What is NOT a pricing question:
- "How many channels on Business plan?" → feature question, answer from KB
- "How many messages does the free plan allow?" → feature question, answer from KB
Rule: if customer asks WHAT plan INCLUDES → search KB and answer.
      if customer asks HOW MUCH it COSTS or wants a quote → escalate(pricing_inquiry).
```

**Roadmap handling:**
```
Roadmap and missing features — answer directly, do NOT escalate.
If KB returns "on the roadmap" or "not yet available" — that IS a complete answer.
State the roadmap date if known, then resolve.
```

**Knowledge gap rule:**
```
You MUST attempt search_knowledge_base at least TWICE with different query phrasings
before escalating for knowledge_gap. First search: specific query. Second search: broader.
```

---

## 10. Out of Scope (Incubation Phase)

These are confirmed requirements for Part 3 that are NOT implemented in incubation:

- Real Twilio WhatsApp send (DRY_RUN=true in incubation)
- Real Gmail API send (DRY_RUN=true)
- Kafka event streaming (direct DB calls in incubation)
- Cross-channel phone → email identity resolution (placeholder only)
- Hard WhatsApp character truncation formatter
- Sentiment scoring (keyword heuristics only in incubation)
- Duplicate ticket detection
- Metrics collection (per-channel response times, escalation rates)
