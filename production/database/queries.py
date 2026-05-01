"""
Async database access functions — all agent tools call these.
Pool is initialized once at app startup via init_pool() / close_pool().
"""

import logging
import os
from typing import Optional

import asyncpg

logger = logging.getLogger(__name__)

_pool: asyncpg.Pool | None = None

DB_DSN = (
    f"postgresql://{os.getenv('POSTGRES_USER', 'postgres')}"
    f":{os.getenv('POSTGRES_PASSWORD', 'fte_dev_pass')}"
    f"@{os.getenv('POSTGRES_HOST', 'localhost')}"
    f":{os.getenv('POSTGRES_PORT', '5432')}"
    f"/{os.getenv('POSTGRES_DB', 'fte_db')}"
)


async def init_pool():
    global _pool
    _pool = await asyncpg.create_pool(DB_DSN, min_size=2, max_size=10)
    logger.info("DB pool initialized")


async def close_pool():
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


async def _get() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(DB_DSN, min_size=2, max_size=10)
    return _pool


# ─── Customer & Ticket ────────────────────────────────────────────────────────

async def get_email_by_phone(phone: str) -> Optional[str]:
    """Look up a customer's email by phone number via customer_identifiers."""
    pool = await _get()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT c.email FROM customers c
            JOIN customer_identifiers ci ON ci.customer_id = c.id
            WHERE ci.identifier_type = 'whatsapp'
              AND ci.identifier_value = $1
            LIMIT 1
            """,
            phone,
        )
        return row["email"] if row else None


async def create_ticket(
    email: str,
    name: str,
    channel: str,
    subject: str,
    message: str,
    phone: Optional[str] = None,
) -> dict:
    pool = await _get()
    async with pool.acquire() as conn:
        customer = await conn.fetchrow(
            """
            INSERT INTO customers (email, name)
            VALUES ($1, $2)
            ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name
            RETURNING id
            """,
            email, name,
        )
        cid = customer["id"]

        # Link phone to customer for cross-channel identity.
        # DO UPDATE so a real-email customer claiming a phone reclaims it from a placeholder.
        if phone:
            await conn.execute(
                """
                INSERT INTO customer_identifiers (customer_id, identifier_type, identifier_value)
                VALUES ($1, 'whatsapp', $2)
                ON CONFLICT (identifier_type, identifier_value) DO UPDATE SET customer_id = EXCLUDED.customer_id
                """,
                cid, phone,
            )

        conv = await conn.fetchrow(
            "INSERT INTO conversations (customer_id, initial_channel) VALUES ($1, $2) RETURNING id",
            cid, channel,
        )
        conv_id = conv["id"]

        ticket = await conn.fetchrow(
            """
            INSERT INTO tickets (conversation_id, customer_id, source_channel, resolution_notes)
            VALUES ($1, $2, $3, $4)
            RETURNING id
            """,
            conv_id, cid, channel,
            f'{{"subject": "{subject}"}}',
        )
        tid = ticket["id"]

        await conn.execute(
            """
            INSERT INTO messages (conversation_id, channel, direction, role, content)
            VALUES ($1, $2, 'inbound', 'customer', $3)
            """,
            conv_id, channel, message,
        )

        return {
            "ticket_id": str(tid),
            "conversation_id": str(conv_id),
            "customer_id": str(cid),
        }


async def get_customer_history(email: str) -> list[dict]:
    pool = await _get()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT
                t.id AS ticket_id,
                t.source_channel,
                t.status,
                t.created_at,
                t.resolution_notes
            FROM tickets t
            JOIN customers c ON c.id = t.customer_id
            WHERE c.email = $1
            ORDER BY t.created_at DESC
            LIMIT 10
            """,
            email,
        )
        return [dict(r) for r in rows]


async def escalate_ticket(ticket_id: str, reason: str, assigned_to: str):
    pool = await _get()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE tickets
            SET status = 'escalated',
                resolution_notes = jsonb_set(
                    COALESCE(resolution_notes::jsonb, '{}'::jsonb),
                    '{escalation_reason}',
                    to_jsonb($2::text)
                ) || jsonb_build_object('assigned_to', $3::text)
            WHERE id = $1::uuid
            """,
            ticket_id, reason, assigned_to,
        )


async def resolve_ticket(ticket_id: str):
    pool = await _get()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE tickets SET status = 'resolved' WHERE id = $1::uuid AND status = 'open'",
            ticket_id,
        )


async def log_message(
    ticket_id: str,
    channel: str,
    direction: str,
    role: str,
    content: str,
    delivery_status: str = "sent",
):
    pool = await _get()
    async with pool.acquire() as conn:
        conv = await conn.fetchrow(
            "SELECT conversation_id FROM tickets WHERE id = $1::uuid",
            ticket_id,
        )
        if conv:
            await conn.execute(
                """
                INSERT INTO messages (conversation_id, channel, direction, role, content, delivery_status)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                conv["conversation_id"], channel, direction, role, content, delivery_status,
            )


# ─── Knowledge Base ───────────────────────────────────────────────────────────

async def search_kb(
    vec_str: str,
    limit: int = 3,
    threshold: float = 0.35,
) -> list[dict]:
    pool = await _get()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT title, content,
                   1 - (embedding <=> $1::vector) AS similarity
            FROM knowledge_base
            WHERE 1 - (embedding <=> $1::vector) >= $3
            ORDER BY embedding <=> $1::vector
            LIMIT $2
            """,
            vec_str, limit, threshold,
        )
        return [dict(r) for r in rows]


# ─── Metrics ─────────────────────────────────────────────────────────────────

async def record_metric(name: str, value: float, channel: Optional[str] = None):
    pool = await _get()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO agent_metrics (metric_name, metric_value, channel) VALUES ($1, $2, $3)",
            name, value, channel,
        )
