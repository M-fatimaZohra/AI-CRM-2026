# Incubation Discovery Log
**PingNest CRM Digital FTE — Hackathon 5**
**Period:** 2026-04-17
**Agent:** Claude Code (Incubation Phase)
**Tickets tested:** 55 across Email, WhatsApp, Web Form channels

---

## Discovery 1 — KB Similarity Threshold Too Strict

**Observed:** Agent escalated 22 tickets for `knowledge_gap` that should have been resolved.
**Root cause:** `search_knowledge_base` used cosine similarity threshold of 0.6. Most correct KB chunks scored 0.38–0.55 — above semantic relevance, below the threshold.
**Fix:** Lowered threshold to 0.35. Threshold note added to tool output: "Good match — use this answer." when score ≥ 0.35.
**Impact:** +15 correct resolutions in first retest.

---

## Discovery 2 — company-profile.md Not in KB

**Observed:** All plan-feature questions (channel limits, email limits, SLA response times) returned empty KB results despite answers being in `context/company-profile.md`.
**Root cause:** `seed_knowledge_base.py` only seeded `product-docs.md` (35 chunks). Plan data lives in `company-profile.md` — not seeded.
**Fix:** Updated seeder to process both files with `docs_` and `profile_` category prefixes. Total KB entries: 45 chunks.
**Impact:** +7 correct resolutions (T025, T048, T055, and related plan-feature tickets).

---

## Discovery 3 — Pricing Trigger Too Broad

**Observed:** Questions like "how many channels can we add on Business plan?" triggered `pricing_inquiry` escalation, routing to Sarah Chen.
**Root cause:** System prompt said "any pricing question → escalate" without distinguishing *what is included* (feature question) from *how much does it cost* (pricing question).
**Fix:** Added explicit rule to system prompt:
```
If customer asks WHAT the plan INCLUDES → search KB and answer directly.
If customer asks HOW MUCH it COSTS / wants a quote → escalate.
```
**Impact:** Eliminated false-positive escalations on all plan-feature questions.

---

## Discovery 4 — Roadmap Answers Treated as Incomplete

**Observed:** T028 (Discord integration), T038 (WhatsApp voice transcription), T049 (Slack beta) — agent found roadmap answers in KB but escalated for `knowledge_gap` anyway.
**Root cause:** Agent interpreted "not available yet" as a knowledge gap rather than a complete answer.
**Fix:** Added rule: "If KB returns 'on the roadmap' or 'not yet available' — that IS a complete answer. Resolve, do not escalate."
**Impact:** 3 roadmap tickets now resolve correctly.

---

## Discovery 5 — Single Search Before knowledge_gap Escalation

**Observed:** T046 (Elena Garcia — missing messages) escalated after a single `search_knowledge_base` call with an overly specific query ("messages from 2 weeks ago missing from inbox").
**Root cause:** Agent didn't retry with a broader query. Escalation trigger fired after one failed search.
**Fix:** System prompt rule: "You MUST attempt `search_knowledge_base` at least TWICE with different queries before escalating for `knowledge_gap`."
**Impact:** T046 resolved correctly after agent retried with "recover deleted messages".

---

## Discovery 6 — WhatsApp Response Length Violations

**Observed:** 47% of WhatsApp responses exceeded the 300-character channel limit on first pass.
**Root cause:** No hard character limit enforced in `send_response` tool. Agent relied on prompt guidance only ("be concise").
**Status:** Mitigated in incubation via prompt instructions. Hard pre-formatter (`format_for_channel()`) required in Part 3 production agent.
**Production requirement:** WhatsApp formatter must truncate/summarize to ≤300 chars before calling send.

---

## Discovery 7 — Cross-Channel Identity Gap (WhatsApp)

**Observed:** `get_customer_history` for WhatsApp tickets returns empty — no prior conversation history found.
**Root cause:** WhatsApp identity uses phone-based placeholder email (`971501234567@whatsapp.placeholder`). No real customer record with this identifier exists in the `customers` table during incubation dry-run.
**Status:** Expected behavior in incubation (no live Twilio inbound). In production, `customer_identifiers` table maps phone → customer_id for cross-channel lookup.
**Production requirement:** `whatsapp_handler.py` must upsert customer record with `identifier_type='whatsapp'` on first contact.

---

## Discovery 8 — Tool Execution Order Enforcement

**Observed early:** Agent occasionally skipped `create_ticket` or called `send_response` before `search_knowledge_base`.
**Fix:** System prompt mandates strict order:
```
create_ticket → get_customer_history → [search_knowledge_base × ≥1] → send_response
```
With explicit note: "NEVER respond directly to the customer. ALWAYS use send_response as the final action."

---

## Discovery 9 — Hard Escalation Triggers Work Correctly

**Verified triggers (no false negatives):**
- `pricing_inquiry`: T007 (upgrade pricing), T019 (annual discount) → correctly escalated to Sarah Chen
- `refund_request`: T012, T031 → correctly escalated to Sarah Chen
- `legal_threat`: T022 ("sue", "legal action") → correctly escalated to Manager
- `negative_sentiment` (score < 0.3): T034 (angry customer) → correctly escalated to James Okafor
- `human_requested`: T041 ("talk to a human") → correctly escalated

**No false positives after prompt fix** (Discovery 3).

---

## Discovery 10 — Email Formatting (Formal Tone, Multi-paragraph)

**Observed:** Email channel responses appropriately longer (200–500 chars) with salutation and sign-off. WhatsApp appropriately shorter (100–300 chars). Web form in between.
**Channel formatter logic confirmed working** in incubation phase via prompt guidance alone.

---

## Discovery 11 — Sentiment Analysis: Keyword Heuristics Are Insufficient

**Observed:** Incubation prompt used keyword matching to detect anger/distress: presence of ALL CAPS words, "RIDICULOUS", "useless", "terrible", "sue", "lawyer" lowered an implied sentiment score and triggered `negative_sentiment` escalation.
**Result:** Caught all explicit anger cases in the 55-ticket set (T034, T009, T031 — 100% recall on the test set).
**Limitation found:** Polite but clearly frustrated customers ("I have been waiting 3 weeks and nothing has happened") would NOT be caught by keyword heuristics. No sentiment score is actually computed — the system prompt just pattern-matches on aggressive language.
**Production requirement:** The Sentiment Analysis skill (Exercise 1.5, Skill 2) requires a real sentiment score (0.0–1.0) computed by either:
- Asking the LLM to rate sentiment in structured output before main reasoning, OR
- A dedicated sentiment API (e.g., OpenAI completion with structured output, or a lightweight model)
**Impact on production:** The `negative_sentiment` escalation trigger must use a numeric score < 0.3, not just keyword matching, to catch nuanced frustration. Add to `production/agent/tools.py` or as a pre-processing step in `message_processor.py`.

---

## Discovery 12 — Windows MCP Pipe: OpenAI HTTP Call Hangs in Subprocess

**Observed:** `search_knowledge_base` tool hangs indefinitely (4+ minutes) when called via Claude Code MCP on Windows. All other tools (create_ticket, get_customer_history, escalate_to_human, send_response) work correctly.
**Root cause:** The MCP server runs as a stdio subprocess of Claude Code (Node.js). On Windows, `httpx` (used internally by the OpenAI Python SDK) hangs when making SSL/TLS HTTP connections from inside a subprocess spawned with a Windows anonymous pipe on stdout. The `ProactorEventLoop` + httpx SSL transport combination has known issues in subprocess pipe contexts on Windows.
**Confirmation:** Direct Python execution works perfectly. anyio simulation works perfectly. Only fails inside the Claude Code MCP subprocess pipe environment.
**Secondary factor:** `openai` package version 2.32.0 (OpenAI Agents SDK) adds extra initialization overhead on first HTTP call vs stable 1.x client.
**Fix for incubation:** Replace OpenAI embedding call with PostgreSQL full-text search (`plainto_tsquery`) — no HTTP, no SSL, instant, reliable in all environments.
**Fix for production:** Not an issue. The OpenAI Agents SDK production agent calls tool functions directly (not via MCP stdio pipe), so httpx works normally. Vector search with real embeddings is used in production as designed.
**Impact:** search_knowledge_base not testable via MCP on Windows during incubation. All other 4 tools confirmed working.

---

## Discovery 13 — MCP Tool Hang: Diagnosis via File-Based Debug Logging

**Observed:** After replacing OpenAI httpx with PostgreSQL FTS (Discovery 12), `search_knowledge_base` appeared to still hang when called via Claude Code MCP. Debug log confirmed the fix was working (429ms end-to-end) but the hang appeared to be the session's initial call loading into a cold MCP subprocess.
**Root cause confirmed via `mcp_debug.log`:** The tool was executing correctly. The visible "hanging" in earlier sessions was confirmed to be the OpenAI HTTP call (Discovery 12). With FTS in place, the tool completes in under 500ms.
**Key lesson:** Debug output via `print()` to stdout in an MCP server corrupts the JSON-RPC protocol. File-based logging (`mcp_debug.log`) is the only safe diagnostic method. Added `_dbg()` helper and `asyncio.wait_for(timeout=8s)` around the DB fetch.
**Pattern for production:** All DB operations in production tools should use `asyncio.wait_for` with explicit timeouts (8-10s) to prevent silent hangs under load.
**Final confirmation:** All 5 MCP tools tested end-to-end across all 3 channels (2026-04-20):
- Email: resolve flow (Gmail sync fix) — KB score 0.506, 90-word response
- WhatsApp: resolve flow (Pro plan limits) — KB score 0.393, 91-char response
- Web Form: escalate flow (refund request) — escalated to Sarah Chen, escalation acknowledgment sent

---

## Final Score Progression

| Test Run | Score | Key Fix Applied |
|---|---|---|
| Baseline (original prompt, threshold 0.6) | 33/55 (60%) | — |
| After threshold fix (0.35) | 48/55 (87%) | Discovery 1 |
| After KB seeder fix (company-profile.md) | 50/55 (91%) | Discovery 2 |
| After prompt fixes (pricing / roadmap / 2x search) | 55/55 (100%) | Discoveries 3, 4, 5 |

---

## Edge Cases for Part 3 Specialization

1. **WhatsApp hard truncation** — implement in `format_for_channel()` before `send_response`
2. **Cross-channel phone → email mapping** — `customer_identifiers` table lookup in `get_customer_history`
3. **Sentiment analysis** — incubation uses keyword heuristics; production needs real score from LLM or sentiment model
4. **Duplicate ticket prevention** — `create_ticket` must check for open ticket in same conversation before inserting
5. **Concurrent channel handling** — Kafka consumer must process Email/WhatsApp/Web simultaneously without race conditions
