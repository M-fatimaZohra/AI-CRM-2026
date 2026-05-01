"""
Incubation Prototype Agent — runs sample tickets through 5 tools against the real DB.

Usage:
    uv run python incubation/prototype_agent.py              # all 55 tickets
    uv run python incubation/prototype_agent.py --ticket T001
    uv run python incubation/prototype_agent.py --filter escalate
    uv run python incubation/prototype_agent.py --channel whatsapp
"""

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import asyncpg
from agents import Agent, Runner, function_tool
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

# ─── Config ───────────────────────────────────────────────────────────────────

DB_DSN = (
    f"postgresql://{os.getenv('POSTGRES_USER', 'postgres')}"
    f":{os.getenv('POSTGRES_PASSWORD', 'fte_dev_pass')}"
    f"@{os.getenv('POSTGRES_HOST', 'localhost')}"
    f":{os.getenv('POSTGRES_PORT', '5432')}"
    f"/{os.getenv('POSTGRES_DB', 'fte_db')}"
)
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
TICKETS_PATH = Path(__file__).parent.parent / "context" / "sample-tickets.json"
tickets: list[dict] = json.loads(TICKETS_PATH.read_text(encoding="utf-8"))

_pool: asyncpg.Pool | None = None
_current_ticket_id = "unknown"
_tool_call_log: list[dict] = []


async def db() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(DB_DSN, min_size=1, max_size=5)
    return _pool


def log(tool: str, args: dict, result: str):
    _tool_call_log.append({"ticket_id": _current_ticket_id, "tool": tool})
    preview = json.dumps(args)[:100]
    print(f"  -> [{tool}] {preview}", flush=True)


# ─── System Prompt ────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are the Customer Success AI Agent for PingNest — a unified notification SaaS.

## MANDATORY Tool Execution Order — never skip, never reorder
1. create_ticket       → ALWAYS first. Log the interaction.
2. get_customer_history → ALWAYS second. Check for prior contact.
3. search_knowledge_base → ALWAYS third (max 2 attempts).
4. escalate_to_human   → ONLY when triggered (see rules below).
5. send_response       → ALWAYS last. Never reply directly.

## Hard Escalation Rules — MANDATORY, NO EXCEPTIONS
Call escalate_to_human immediately if ANY trigger is met:
- Customer asks the COST or PRICE of a plan ("how much does Pro cost?", "what is the price?", "any discounts?") → reason: pricing_inquiry
- Refund, money back, incorrect charge → reason: refund_request
- lawyer, legal, sue, attorney, court, GDPR complaint, HIPAA, BAA, regulatory → reason: legal_threat
- Message contains ALL CAPS sentences, explicit anger words (furious, unacceptable, outrageous), OR references a previous unresolved ticket ("still not resolved", "never resolved", "workaround didn't work") → reason: negative_sentiment — escalate BEFORE searching KB
- Customer says "human", "agent", "person", "real person", "talk to someone" → reason: human_requested
- KB searches failed to find a SPECIFIC answer to the customer's question → reason: knowledge_gap (see Knowledge Gap Rule)

## IMPORTANT — What is NOT a pricing question
These are FEATURE questions — search the KB and answer directly, do NOT escalate:
- "How many channels can I add on the Business plan?" → answer: unlimited
- "How many messages does the free plan allow?" → answer: 500/month
- "What features does Pro include?" → answer from KB
- "Does Business plan have team inbox?" → answer: yes
Rule: if the customer asks WHAT a plan INCLUDES → answer. If they ask HOW MUCH it COSTS → escalate.

## Roadmap and Missing Features — answer directly, do NOT escalate
If the KB returns that a feature is "on the roadmap" or "not yet available":
- That IS a complete answer. State the roadmap date and that is sufficient.
- Do NOT escalate just because a feature is missing.
- Example: "WhatsApp voice transcription is on our roadmap for Q3 2026. Manual transcription is needed for now."

## Knowledge Gap Rule
- A KB result only counts as a useful answer if it EXPLICITLY states the answer to the customer's question. Do NOT infer, construct, or reason answers from tangentially related content.
- If the first search returns a confident, specific answer → use it immediately. Do NOT search again.
- If the first search returns NO match or an off-topic result → search ONCE more with a different query.
- After 2 searches with no specific answer → escalate for knowledge_gap.
- NEVER escalate for knowledge_gap if you have already found a specific answer in the KB.

## Developer/API Questions
- Questions about outbound webhooks, event subscriptions, programmatic API features, or developer integrations that are NOT explicitly documented in the KB → escalate for knowledge_gap.
- Do NOT construct answers about API capabilities from integration guides or other general content.

Escalate to: Sarah Chen (pricing/refund/legal/sentiment), James Okafor (technical gap)

## Channel Response Limits — STRICT
- email: formal, greeting + signature, MAX 500 words
- whatsapp: no greeting, conversational, MAX 300 characters
- web_form: semi-formal, MAX 300 words

## PingNest Plans (for answering feature questions)
Free ($0/mo): 2 channels, 500 messages/mo, read-only inbox
Pro ($12/mo): 5 channels, unlimited messages, replies enabled, 14-day free trial
Business ($39/mo): unlimited channels, team inbox, API access, SMS alerts, SLA 2hr response

Never quote plan prices in response — escalate if customer asks about cost.
Never promise refunds — always escalate.
Always end by calling send_response.
"""

# ─── Tools ────────────────────────────────────────────────────────────────────


@function_tool
async def create_ticket(
    customer_email: str,
    customer_name: str,
    channel: str,
    subject: str,
    message: str,
) -> str:
    """ALWAYS call FIRST. Creates ticket in CRM. Returns ticket_id and conversation_id."""
    pool = await db()
    async with pool.acquire() as conn:
        customer = await conn.fetchrow(
            """
            INSERT INTO customers (email, name)
            VALUES ($1, $2)
            ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name
            RETURNING id
            """,
            customer_email, customer_name,
        )
        cid = customer["id"]

        conv = await conn.fetchrow(
            "INSERT INTO conversations (customer_id, initial_channel) VALUES ($1, $2) RETURNING id",
            cid, channel,
        )
        conv_id = conv["id"]

        ticket = await conn.fetchrow(
            """
            INSERT INTO tickets (customer_id, conversation_id, source_channel, category, resolution_notes)
            VALUES ($1, $2, $3, 'general', $4)
            RETURNING id
            """,
            cid, conv_id, channel, json.dumps({"subject": subject}),
        )
        ticket_id = str(ticket["id"])

        await conn.execute(
            """
            INSERT INTO messages (conversation_id, channel, direction, role, content)
            VALUES ($1, $2, 'inbound', 'customer', $3)
            """,
            conv_id, channel, message,
        )

    result = json.dumps({"ticket_id": ticket_id, "conversation_id": str(conv_id), "status": "created"})
    log("create_ticket", {"email": customer_email, "channel": channel}, result)
    return result


@function_tool
async def get_customer_history(customer_email: str, limit: int = 5) -> str:
    """Call SECOND. Returns prior tickets for this customer across all channels."""
    pool = await db()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT t.id, t.source_channel, t.status, t.created_at, t.resolution_notes
            FROM tickets t
            JOIN customers c ON c.id = t.customer_id
            WHERE c.email = $1
            ORDER BY t.created_at DESC
            LIMIT $2
            """,
            customer_email, limit,
        )

    history = []
    for r in rows:
        notes = {}
        try:
            notes = json.loads(r["resolution_notes"] or "{}")
        except Exception:
            pass
        history.append({
            "ticket_id": str(r["id"]),
            "channel": r["source_channel"],
            "subject": notes.get("subject", ""),
            "status": r["status"],
            "created_at": r["created_at"].isoformat(),
        })

    result = json.dumps({"history": history, "count": len(history)})
    log("get_customer_history", {"email": customer_email}, result)
    return result


@function_tool
async def search_knowledge_base(query: str, top_k: int = 3) -> str:
    """Call THIRD. Semantic search product docs. If top result score < 0.6, consider escalating after 2 attempts."""
    openai = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    resp = await openai.embeddings.create(model="text-embedding-3-small", input=query)
    vec = resp.data[0].embedding
    vec_str = "[" + ",".join(str(v) for v in vec) + "]"

    pool = await db()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT title, content, 1 - (embedding <=> $1::vector) AS similarity
            FROM knowledge_base
            ORDER BY embedding <=> $1::vector
            LIMIT $2
            """,
            vec_str, top_k,
        )

    results = [
        {"title": r["title"], "content": r["content"][:500], "similarity": round(float(r["similarity"]), 3)}
        for r in rows
    ]
    top_score = results[0]["similarity"] if results else 0.0
    note = "Good match — use this answer." if top_score >= 0.35 else "Very low confidence — escalate after 2nd failed search."

    result = json.dumps({"results": results, "top_score": top_score, "note": note})
    log("search_knowledge_base", {"query": query[:60]}, result)
    return result


@function_tool
async def escalate_to_human(
    ticket_id: str,
    reason_code: str,
    assigned_to: str,
    notes: str = "",
) -> str:
    """Escalate to human. Required for: pricing_inquiry, refund_request, legal_threat, negative_sentiment, knowledge_gap, human_requested."""
    import uuid
    pool = await db()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE tickets
            SET status = 'escalated', priority = 'high',
                resolution_notes = $2
            WHERE id = $1
            """,
            uuid.UUID(ticket_id),
            json.dumps({"escalation_reason": reason_code, "assigned_to": assigned_to, "notes": notes}),
        )
        await conn.execute(
            """
            UPDATE conversations SET status = 'escalated', escalated_to = $2
            WHERE id = (SELECT conversation_id FROM tickets WHERE id = $1)
            """,
            uuid.UUID(ticket_id), assigned_to,
        )

    result = json.dumps({"escalated": True, "reason_code": reason_code, "assigned_to": assigned_to})
    log("escalate_to_human", {"reason": reason_code, "to": assigned_to}, result)
    return result


@function_tool
async def send_response(
    ticket_id: str,
    channel: str,
    customer_email: str,
    customer_name: str,
    response_text: str,
    escalated: bool = False,
) -> str:
    """ALWAYS call LAST. Sends response. Enforces: whatsapp=300 chars, email=500 words, web_form=300 words."""
    import uuid

    violations = []
    if channel == "whatsapp" and len(response_text) > 300:
        violations.append(f"OVER LIMIT: {len(response_text)} chars (max 300)")
    if channel == "email" and len(response_text.split()) > 500:
        violations.append(f"OVER LIMIT: {len(response_text.split())} words (max 500)")
    if channel == "web_form" and len(response_text.split()) > 300:
        violations.append(f"OVER LIMIT: {len(response_text.split())} words (max 300)")

    pool = await db()
    async with pool.acquire() as conn:
        conv = await conn.fetchrow(
            "SELECT conversation_id FROM tickets WHERE id = $1", uuid.UUID(ticket_id)
        )
        if conv:
            await conn.execute(
                """
                INSERT INTO messages (conversation_id, channel, direction, role, content)
                VALUES ($1, $2, 'outbound', 'agent', $3)
                """,
                conv["conversation_id"], channel, response_text,
            )
        new_status = "escalated" if escalated else "resolved"
        await conn.execute(
            "UPDATE tickets SET status = $2, resolved_at = NOW() WHERE id = $1",
            uuid.UUID(ticket_id), new_status,
        )
        await conn.execute(
            "UPDATE conversations SET status = $2 WHERE id = (SELECT conversation_id FROM tickets WHERE id = $1)",
            uuid.UUID(ticket_id), new_status,
        )

    if DRY_RUN:
        sep = "-" * 60
        print(f"\n{sep}", flush=True)
        print(f"[DRY RUN] {channel.upper()} -> {customer_name} <{customer_email}>", flush=True)
        print(f"({len(response_text)} chars / {len(response_text.split())} words)", flush=True)
        print(response_text[:400], flush=True)
        if violations:
            print(f"VIOLATIONS: {violations}", flush=True)
        print(sep, flush=True)

    result = json.dumps({
        "sent": True, "dry_run": DRY_RUN,
        "channel": channel, "chars": len(response_text),
        "violations": violations,
    })
    log("send_response", {"channel": channel, "chars": len(response_text)}, result)
    return result


# ─── Agent ────────────────────────────────────────────────────────────────────

agent = Agent(
    name="CustomerSuccessFTE",
    instructions=SYSTEM_PROMPT,
    tools=[create_ticket, get_customer_history, search_knowledge_base, escalate_to_human, send_response],
    model="gpt-4o-mini",
)

# ─── Run single ticket ────────────────────────────────────────────────────────


async def run_ticket(t: dict) -> dict:
    global _current_ticket_id
    _current_ticket_id = t["ticket_id"]

    customer_email = t.get("customer_email") or (
        t.get("customer_phone", "unknown").replace("+", "") + "@whatsapp.placeholder"
    )
    customer_name = t.get("customer_name", "Customer")
    channel = t["channel"]
    message = t["message"]
    subject = t.get("subject", message[:60])

    prompt = (
        f"Channel: {channel}\n"
        f"Customer: {customer_name}\n"
        f"Email: {customer_email}\n"
        f"Plan: {t.get('plan', 'Unknown')}\n"
        f"Subject: {subject}\n"
        f"Message: {message}\n\n"
        f"Process this ticket. Follow the mandatory tool order."
    )

    print(f"\n{'-'*70}", flush=True)
    print(f"[{t['ticket_id']}] {channel.upper()} | {customer_name} | {subject[:50]}", flush=True)
    print(f"Expected: {'ESCALATE (' + t.get('escalation_reason','') + ')' if t.get('escalate') else 'RESOLVE'}", flush=True)

    start = time.time()
    try:
        result = await Runner.run(agent, prompt, max_turns=20)
        elapsed = time.time() - start

        my_logs = [e for e in _tool_call_log if e["ticket_id"] == t["ticket_id"]]
        tool_names = [e["tool"] for e in my_logs]
        escalated = "escalate_to_human" in tool_names
        responded = "send_response" in tool_names
        correct = escalated == t.get("escalate", False)

        status = "OK" if correct else "WRONG"
        print(f"  [{status}] {'escalated' if escalated else 'resolved'} | send_response={responded} | {elapsed:.1f}s", flush=True)

        return {
            "ticket_id": t["ticket_id"],
            "expected_escalate": t.get("escalate", False),
            "actual_escalate": escalated,
            "send_response_called": responded,
            "tools_called": tool_names,
            "elapsed_s": round(elapsed, 1),
            "correct": correct,
        }
    except Exception as e:
        elapsed = time.time() - start
        print(f"  [ERROR] {e} | {elapsed:.1f}s", flush=True)
        return {"ticket_id": t["ticket_id"], "error": str(e), "correct": False}


# ─── Main ─────────────────────────────────────────────────────────────────────


async def main(filter_ticket, filter_action, filter_channel, filter_ids=None, output_file="run_results.json"):
    filtered = tickets[:]
    if filter_ids:
        filtered = [t for t in filtered if t["ticket_id"] in filter_ids]
    elif filter_ticket:
        filtered = [t for t in filtered if t["ticket_id"] == filter_ticket]
    if filter_action == "escalate":
        filtered = [t for t in filtered if t.get("escalate")]
    elif filter_action == "resolve":
        filtered = [t for t in filtered if not t.get("escalate")]
    if filter_channel:
        filtered = [t for t in filtered if t["channel"] == filter_channel]

    print(f"Running {len(filtered)} tickets...", flush=True)
    results = []
    for t in filtered:
        r = await run_ticket(t)
        results.append(r)

    correct = sum(1 for r in results if r.get("correct"))
    errors = sum(1 for r in results if "error" in r)
    no_resp = sum(1 for r in results if not r.get("send_response_called") and "error" not in r)

    print(f"\n{'='*70}", flush=True)
    print(f"RESULTS: {correct}/{len(results)} correct | {errors} errors | {no_resp} missing send_response", flush=True)

    wrong = [r for r in results if not r.get("correct") and "error" not in r]
    if wrong:
        print("\nWRONG DECISIONS:", flush=True)
        for r in wrong:
            exp = "ESCALATE" if r["expected_escalate"] else "RESOLVE"
            act = "ESCALATE" if r["actual_escalate"] else "RESOLVE"
            print(f"  {r['ticket_id']}: expected {exp}, got {act} | tools={r.get('tools_called', [])}", flush=True)

    out = Path(output_file) if Path(output_file).is_absolute() else Path(__file__).parent.parent / output_file
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved: {out}", flush=True)

    pool = await db()
    await pool.close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticket", help="Run one ticket by ID")
    parser.add_argument("--filter", choices=["escalate", "resolve"])
    parser.add_argument("--channel", choices=["email", "whatsapp", "web_form"])
    parser.add_argument("--ids", help="Comma-separated ticket IDs to run")
    parser.add_argument("--output", default="run_results.json", help="Output filename")
    args = parser.parse_args()
    ids = args.ids.split(",") if args.ids else None
    asyncio.run(main(args.ticket, args.filter, args.channel, filter_ids=ids, output_file=args.output))
