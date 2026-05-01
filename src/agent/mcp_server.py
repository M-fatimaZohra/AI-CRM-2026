"""
Incubation MCP Server — 5 tools for the Customer Success FTE prototype.

Start with:
    uv run python incubation/mcp_server.py

Tools:
  1. create_ticket
  2. get_customer_history
  3. search_knowledge_base
  4. escalate_to_human
  5. send_response
"""

import asyncio
import json
import os
from datetime import datetime, timezone

import asyncpg
from dotenv import load_dotenv
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

load_dotenv()

DB_DSN = (
    f"postgresql://{os.getenv('POSTGRES_USER', 'postgres')}"
    f":{os.getenv('POSTGRES_PASSWORD', 'fte_dev_pass')}"
    f"@{os.getenv('POSTGRES_HOST', 'localhost')}"
    f":{os.getenv('POSTGRES_PORT', '5432')}"
    f"/{os.getenv('POSTGRES_DB', 'fte_db')}"
)

DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"

# ─── DB connection pool (shared) ─────────────────────────────────────────────

_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncio.wait_for(
            asyncpg.create_pool(DB_DSN, min_size=1, max_size=5), timeout=10.0
        )
    return _pool


# ─── Server ──────────────────────────────────────────────────────────────────

server = Server("fte-customer-success")


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="create_ticket",
            description=(
                "ALWAYS call this FIRST. Creates a support ticket in the CRM database. "
                "Call before any other tool."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_email": {"type": "string", "description": "Customer email address"},
                    "customer_name": {"type": "string", "description": "Customer full name"},
                    "channel": {
                        "type": "string",
                        "enum": ["email", "whatsapp", "web_form"],
                        "description": "Channel the message came from",
                    },
                    "subject": {"type": "string", "description": "Short ticket subject"},
                    "message": {"type": "string", "description": "Full customer message text"},
                    "plan": {
                        "type": "string",
                        "description": "Customer plan: Free, Pro, or Business",
                    },
                },
                "required": ["customer_email", "customer_name", "channel", "subject", "message"],
            },
        ),
        Tool(
            name="get_customer_history",
            description=(
                "Fetch prior support conversations for this customer across ALL channels. "
                "Call SECOND, after create_ticket. Use to check if customer contacted before."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "customer_email": {
                        "type": "string",
                        "description": "Customer email to look up history for",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Max number of prior tickets to return (default 5)",
                        "default": 5,
                    },
                },
                "required": ["customer_email"],
            },
        ),
        Tool(
            name="search_knowledge_base",
            description=(
                "Search the product knowledge base using semantic vector search. "
                "Call THIRD. If no relevant result after 2 searches, escalate instead of guessing."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language query about the customer's issue",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Number of results to return (default 3)",
                        "default": 3,
                    },
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="escalate_to_human",
            description=(
                "Escalate the ticket to a human agent. MANDATORY for: pricing questions, "
                "refund requests, legal threats (lawyer/sue/GDPR), sentiment score < 0.3, "
                "2 failed KB searches, or customer asks for 'human'/'agent'/'person'."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "ticket_id": {"type": "string", "description": "Ticket ID from create_ticket"},
                    "reason_code": {
                        "type": "string",
                        "enum": [
                            "pricing_inquiry",
                            "refund_request",
                            "legal_threat",
                            "negative_sentiment",
                            "knowledge_gap",
                            "human_requested",
                        ],
                        "description": "Reason for escalation",
                    },
                    "assigned_to": {
                        "type": "string",
                        "description": "Who to escalate to: 'Sarah Chen' or 'James Okafor'",
                    },
                    "notes": {
                        "type": "string",
                        "description": "Context notes for the human agent",
                    },
                },
                "required": ["ticket_id", "reason_code", "assigned_to"],
            },
        ),
        Tool(
            name="analyze_sentiment",
            description=(
                "Analyze the sentiment of a customer message. Call on EVERY incoming message "
                "BEFORE create_ticket. Returns score 0.0 (hostile) to 1.0 (positive). "
                "If score < 0.3, escalate immediately — do NOT search KB first."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "message": {
                        "type": "string",
                        "description": "The customer message text to analyze",
                    },
                },
                "required": ["message"],
            },
        ),
        Tool(
            name="send_response",
            description=(
                "ALWAYS call this LAST. Send the response to the customer. "
                "Format MUST match channel: email=formal/500 words max, "
                "whatsapp=concise/300 chars max, web_form=semi-formal/300 words max. "
                "Never respond directly — always use this tool."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "ticket_id": {"type": "string", "description": "Ticket ID from create_ticket"},
                    "channel": {
                        "type": "string",
                        "enum": ["email", "whatsapp", "web_form"],
                    },
                    "customer_email": {"type": "string"},
                    "customer_name": {"type": "string"},
                    "response_text": {
                        "type": "string",
                        "description": "The response to send. Must respect channel length limits.",
                    },
                    "escalated": {
                        "type": "boolean",
                        "description": "True if this is an escalation acknowledgment",
                        "default": False,
                    },
                },
                "required": ["ticket_id", "channel", "customer_email", "customer_name", "response_text"],
            },
        ),
    ]


# ─── Debug helper (file log — safe in MCP subprocess) ─────────────────────────

def _dbg(msg: str) -> None:
    import pathlib
    log = pathlib.Path(__file__).parent / "mcp_debug.log"
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now(timezone.utc).isoformat()} {msg}\n")


# ─── Tool implementations ─────────────────────────────────────────────────────

@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    _dbg(f"call_tool ENTER name={name}")
    pool = await get_pool()
    _dbg(f"call_tool POOL OK name={name}")

    if name == "analyze_sentiment":
        return await _analyze_sentiment(arguments)
    elif name == "create_ticket":
        return await _create_ticket(pool, arguments)
    elif name == "get_customer_history":
        return await _get_customer_history(pool, arguments)
    elif name == "search_knowledge_base":
        return await _search_knowledge_base(pool, arguments)
    elif name == "escalate_to_human":
        return await _escalate_to_human(pool, arguments)
    elif name == "send_response":
        return await _send_response(pool, arguments)
    else:
        return [TextContent(type="text", text=f"Unknown tool: {name}")]


_HOSTILE_KW = {"ridiculous", "useless", "terrible", "stupid", "hate", "awful",
               "garbage", "scam", "lawsuit", "sue", "lawyer", "attorney", "legal",
               "court", "fraud", "liar", "incompetent", "disgusting", "idiot"}

async def _analyze_sentiment(args: dict) -> list[TextContent]:
    """Incubation: keyword heuristics only (no OpenAI HTTP — Windows MCP pipe safe).
    Production uses LLM scoring in production/agent/tools.py."""
    message = args.get("message", "")
    text = message.strip()
    caps_ratio = sum(1 for c in text if c.isupper()) / max(len(text), 1)
    words = set(text.lower().split())
    hits = words & _HOSTILE_KW
    score = 0.5
    if hits:
        score -= 0.15 * len(hits)
    if caps_ratio > 0.4:
        score -= 0.2
    score = round(max(0.0, min(1.0, score)), 2)
    if score < 0.3:
        label = "hostile"
    elif score < 0.5:
        label = "negative"
    elif score < 0.75:
        label = "neutral"
    else:
        label = "positive"
    result = {"score": score, "label": label, "escalate": score < 0.3, "method": "keyword_heuristic"}
    return [TextContent(type="text", text=json.dumps(result))]


async def _create_ticket(pool: asyncpg.Pool, args: dict) -> list[TextContent]:
    import json as _json
    async with pool.acquire() as conn:
        # Upsert customer — spec schema: id, email, phone, name, created_at, metadata
        customer = await conn.fetchrow(
            """
            INSERT INTO customers (email, name, metadata)
            VALUES ($1, $2, $3)
            ON CONFLICT (email) DO UPDATE
              SET name = EXCLUDED.name
            RETURNING id
            """,
            args["customer_email"],
            args["customer_name"],
            _json.dumps({"plan": args.get("plan", "Free")}),
        )
        customer_id = customer["id"]

        # Create conversation — spec: initial_channel (not channel)
        conversation = await conn.fetchrow(
            """
            INSERT INTO conversations (customer_id, initial_channel, status)
            VALUES ($1, $2, 'active')
            RETURNING id
            """,
            customer_id,
            args["channel"],
        )
        conversation_id = conversation["id"]

        # Create ticket — spec: source_channel (not channel), no subject column
        ticket = await conn.fetchrow(
            """
            INSERT INTO tickets (customer_id, conversation_id, source_channel, status, priority, resolution_notes)
            VALUES ($1, $2, $3, 'open', 'medium', $4)
            RETURNING id
            """,
            customer_id,
            conversation_id,
            args["channel"],
            args.get("subject", args["message"][:80]),
        )
        ticket_id = str(ticket["id"])

        # Store inbound message — spec: no ticket_id, needs role
        await conn.execute(
            """
            INSERT INTO messages (conversation_id, direction, role, channel, content)
            VALUES ($1, 'inbound', 'customer', $2, $3)
            """,
            conversation_id,
            args["channel"],
            args["message"],
        )

    return [TextContent(
        type="text",
        text=json.dumps({
            "ticket_id": ticket_id,
            "conversation_id": str(conversation_id),
            "customer_id": str(customer_id),
            "status": "created",
        }),
    )]


async def _get_customer_history(pool: asyncpg.Pool, args: dict) -> list[TextContent]:
    async with pool.acquire() as conn:
        # spec schema: source_channel (not channel), resolution_notes (not subject), no plan_tier
        rows = await conn.fetch(
            """
            SELECT t.id, t.source_channel, t.status, t.created_at,
                   t.resolution_notes, c.name, c.metadata
            FROM tickets t
            JOIN customers c ON c.id = t.customer_id
            WHERE c.email = $1
            ORDER BY t.created_at DESC
            LIMIT $2
            """,
            args["customer_email"],
            args.get("limit", 5),
        )

    if not rows:
        return [TextContent(type="text", text=json.dumps({"history": [], "note": "No prior tickets found."}))]

    history = [
        {
            "ticket_id": str(r["id"]),
            "channel": r["source_channel"],
            "subject": r["resolution_notes"] or "(no subject)",
            "status": r["status"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]
    return [TextContent(type="text", text=json.dumps({"history": history, "count": len(history)}))]




async def _search_knowledge_base(pool: asyncpg.Pool, args: dict) -> list[TextContent]:
    # Incubation mode: PostgreSQL full-text search (no OpenAI HTTP call).
    # Production uses vector embeddings in production/agent/tools.py.
    query = args["query"]
    top_k = args.get("top_k", 3)
    _dbg(f"search_kb START query={query!r}")

    try:
        async with pool.acquire() as conn:
            _dbg("search_kb: pool.acquire() OK")
            rows = await asyncio.wait_for(
                conn.fetch(
                    """
                    SELECT title, content,
                           ts_rank(to_tsvector('english', content), plainto_tsquery('english', $1)) AS similarity
                    FROM knowledge_base
                    WHERE to_tsvector('english', content) @@ plainto_tsquery('english', $1)
                       OR content ILIKE $2
                    ORDER BY similarity DESC
                    LIMIT $3
                    """,
                    query,
                    f"%{query.split()[0]}%",
                    top_k,
                ),
                timeout=8.0,
            )
            _dbg(f"search_kb: fetch OK rows={len(rows)}")
    except asyncio.TimeoutError:
        _dbg("search_kb: TIMEOUT on DB fetch")
        return [TextContent(type="text", text=json.dumps({"error": "DB timeout", "note": "Query timed out after 8s."}))]
    except Exception as e:
        _dbg(f"search_kb: EXCEPTION {e!r}")
        return [TextContent(type="text", text=json.dumps({"error": str(e), "note": "DB error."}))]

    if not rows:
        _dbg("search_kb: no rows found")
        return [TextContent(type="text", text=json.dumps({"results": [], "note": "No results found. Try broader query."}))]

    results = [
        {
            "title": r["title"],
            "content": r["content"][:150],
            "similarity": round(float(r["similarity"]), 3),
        }
        for r in rows
    ]

    top_score = results[0]["similarity"] if results else 0
    note = "Good match found." if top_score > 0.01 else "Low confidence — consider escalating if this is the 2nd search."
    _dbg(f"search_kb: returning {len(results)} results top_score={top_score}")

    return [TextContent(type="text", text=json.dumps({"results": results, "top_score": top_score, "note": note}))]


async def _escalate_to_human(pool: asyncpg.Pool, args: dict) -> list[TextContent]:
    import uuid
    try:
        ticket_uuid = uuid.UUID(args["ticket_id"])
    except ValueError:
        return [TextContent(type="text", text=json.dumps({"error": "Invalid ticket_id"}))]

    async with pool.acquire() as conn:
        # tickets spec columns: status, priority, resolution_notes — no assigned_to/escalation_reason/updated_at
        await conn.execute(
            """
            UPDATE tickets
            SET status = 'escalated',
                priority = 'high',
                resolution_notes = $2
            WHERE id = $1
            """,
            ticket_uuid,
            f"Escalated: {args['reason_code']} — assigned to {args['assigned_to']}. {args.get('notes', '')}",
        )

        # conversations spec columns: escalated_to, resolution_type
        await conn.execute(
            """
            UPDATE conversations
            SET escalated_to = $2,
                resolution_type = 'escalated',
                status = 'escalated'
            WHERE id = (SELECT conversation_id FROM tickets WHERE id = $1)
            """,
            ticket_uuid,
            args["assigned_to"],
        )

    print(
        f"[ESCALATION] ticket={args['ticket_id']} reason={args['reason_code']} "
        f"assigned_to={args['assigned_to']} notes={args.get('notes', '')}",
        flush=True,
    )

    return [TextContent(
        type="text",
        text=json.dumps({
            "escalated": True,
            "ticket_id": args["ticket_id"],
            "reason_code": args["reason_code"],
            "assigned_to": args["assigned_to"],
        }),
    )]


async def _send_response(pool: asyncpg.Pool, args: dict) -> list[TextContent]:
    channel = args["channel"]
    text = args["response_text"]

    # Enforce length limits
    violations = []
    if channel == "whatsapp" and len(text) > 300:
        violations.append(f"WhatsApp response is {len(text)} chars — EXCEEDS 300 char limit")
    if channel == "email" and len(text.split()) > 500:
        violations.append(f"Email response is {len(text.split())} words — EXCEEDS 500 word limit")
    if channel == "web_form" and len(text.split()) > 300:
        violations.append(f"Web form response is {len(text.split())} words — EXCEEDS 300 word limit")

    import uuid
    try:
        ticket_uuid = uuid.UUID(args["ticket_id"])
    except ValueError:
        return [TextContent(type="text", text=json.dumps({"error": "Invalid ticket_id"}))]

    async with pool.acquire() as conn:
        conv = await conn.fetchrow(
            "SELECT conversation_id FROM tickets WHERE id = $1", ticket_uuid
        )
        if conv:
            # messages spec: no ticket_id column, needs role
            await conn.execute(
                """
                INSERT INTO messages (conversation_id, direction, role, channel, content)
                VALUES ($1, 'outbound', 'agent', $2, $3)
                """,
                conv["conversation_id"],
                channel,
                text,
            )
        # tickets spec: no updated_at column
        final_status = "escalated" if args.get("escalated") else "resolved"
        await conn.execute(
            "UPDATE tickets SET status = $2 WHERE id = $1",
            ticket_uuid,
            final_status,
        )
        # update conversation status to match
        await conn.execute(
            """
            UPDATE conversations SET status = $2, resolution_type = $2
            WHERE id = (SELECT conversation_id FROM tickets WHERE id = $1)
            """,
            ticket_uuid,
            final_status,
        )

    if DRY_RUN:
        print(f"\n{'='*60}", flush=True)
        print(f"[DRY RUN] RESPONSE via {channel.upper()}", flush=True)
        print(f"To: {args['customer_name']} <{args['customer_email']}>", flush=True)
        print(f"Text ({len(text)} chars / {len(text.split())} words):", flush=True)
        print(text, flush=True)
        if violations:
            print(f"⚠️  VIOLATIONS: {violations}", flush=True)
        print('='*60, flush=True)

    result = {
        "sent": True,
        "dry_run": DRY_RUN,
        "channel": channel,
        "char_count": len(text),
        "word_count": len(text.split()),
    }
    if violations:
        result["violations"] = violations

    return [TextContent(type="text", text=json.dumps(result))]


# ─── Entry point ──────────────────────────────────────────────────────────────

async def main():
    print("FTE Customer Success MCP Server starting...", flush=True)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
