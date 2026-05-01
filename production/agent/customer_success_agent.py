"""
Production Customer Success Agent — OpenAI Agents SDK.
Receives a normalized ticket dict and runs the full tool loop.
"""

import asyncio
import logging
import os
import uuid

from agents import Agent, Runner

from production.agent.prompts import CUSTOMER_SUCCESS_SYSTEM_PROMPT
from production.agent.tools import _request_token, _response_store
from production.database import queries as _queries
from production.agent.tools import (
    create_ticket,
    escalate_to_human,
    get_customer_history,
    search_knowledge_base,
    send_response,
)

logger = logging.getLogger(__name__)

# Max 2 concurrent + 4 queued = 6 total in-flight at once.
# Tickets beyond that are dropped to keep the event loop responsive.
_agent_semaphore = asyncio.Semaphore(2)
_agent_queued = 0
_AGENT_QUEUE_MAX = 6

customer_success_agent = Agent(
    name="PingNest Customer Success FTE",
    instructions=CUSTOMER_SUCCESS_SYSTEM_PROMPT,
    tools=[
        create_ticket,
        get_customer_history,
        search_knowledge_base,
        escalate_to_human,
        send_response,
    ],
    model=os.getenv("AGENT_MODEL", "gpt-4o-mini"),
)


async def handle_ticket(ticket: dict) -> dict:
    """
    Run the agent against a normalized ticket.

    ticket dict must contain:
        channel, customer_email, customer_name, subject, message
    """
    channel = ticket.get("channel", "web_form")
    name = ticket.get("customer_name", "Customer")
    email = ticket.get("customer_email", "")
    phone = ticket.get("customer_phone", "")
    subject = ticket.get("subject", "(no subject)")
    message = ticket.get("message", "")

    user_message = (
        f"Channel: {channel}\n"
        f"Customer: {name} <{email}>\n"
        + (f"Phone: {phone}\n" if phone else "")
        + f"Subject: {subject}\n"
        f"Message: {message}"
    )

    global _agent_queued
    if _agent_queued >= _AGENT_QUEUE_MAX:
        logger.warning("Agent queue full (%d) — dropping ticket channel=%s email=%s", _agent_queued, channel, email)
        return {"status": "error", "error": "queue_full"}
    _agent_queued += 1
    try:
        async with _agent_semaphore:
            try:
                token = str(uuid.uuid4())
                _request_token.set(token)
                result = await asyncio.wait_for(
                    Runner.run(
                        customer_success_agent,
                        input=user_message,
                        max_turns=10,
                    ),
                    timeout=25,
                )
                customer_response = _response_store.pop(token, "")
                logger.info("Ticket handled: channel=%s email=%s response_len=%d", channel, email, len(customer_response))

                if phone and email and "@whatsapp.placeholder" not in email:
                    try:
                        pool = await _queries._get()
                        async with pool.acquire() as conn:
                            cid_row = await conn.fetchrow(
                                "SELECT id FROM customers WHERE email = $1", email
                            )
                            if cid_row:
                                db_result = await conn.execute(
                                    """
                                    INSERT INTO customer_identifiers
                                        (customer_id, identifier_type, identifier_value)
                                    VALUES ($1, 'whatsapp', $2)
                                    ON CONFLICT (identifier_type, identifier_value) DO UPDATE SET customer_id = EXCLUDED.customer_id
                                    """,
                                    cid_row["id"], phone,
                                )
                                logger.info("Phone linked/updated: email=%s phone=%s", email, phone)
                    except Exception as _e:
                        logger.warning("post-run phone link failed (non-critical): %s", _e)

                return {"status": "ok", "output": customer_response or result.final_output}
            except asyncio.TimeoutError:
                logger.error("Agent run TIMED OUT (25s) channel=%s email=%s — skipping ticket", channel, email)
                return {"status": "error", "error": "agent_timeout"}
            except Exception as e:
                import traceback
                logger.error("Agent run failed channel=%s email=%s error=%s\n%s", channel, email, e, traceback.format_exc())
                return {"status": "error", "error": str(e)}
    finally:
        _agent_queued -= 1
