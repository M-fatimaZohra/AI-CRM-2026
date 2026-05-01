"""
Web form channel handler — FastAPI router for /support endpoints.
"""

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, EmailStr, field_validator

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/support", tags=["support"])

VALID_CATEGORIES = {"general", "technical", "billing", "feedback", "bug_report"}
VALID_PRIORITIES = {"low", "medium", "high"}


# ─── Pydantic Models ──────────────────────────────────────────────────────────

class SupportFormSubmission(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[str] = None
    subject: str
    category: str = "general"
    priority: str = "medium"
    message: str
    reply_channels: list[str] = ["webform"]

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, v: str) -> str:
        if len(v.strip()) < 2:
            raise ValueError("Name must be at least 2 characters")
        return v.strip()

    @field_validator("subject")
    @classmethod
    def subject_not_empty(cls, v: str) -> str:
        if len(v.strip()) < 3:
            raise ValueError("Subject must be at least 3 characters")
        return v.strip()

    @field_validator("message")
    @classmethod
    def message_not_empty(cls, v: str) -> str:
        if len(v.strip()) < 10:
            raise ValueError("Message must be at least 10 characters")
        return v.strip()

    @field_validator("category")
    @classmethod
    def category_valid(cls, v: str) -> str:
        if v not in VALID_CATEGORIES:
            raise ValueError(f"Category must be one of: {sorted(VALID_CATEGORIES)}")
        return v

    @field_validator("priority")
    @classmethod
    def priority_valid(cls, v: str) -> str:
        if v not in VALID_PRIORITIES:
            raise ValueError(f"Priority must be one of: {sorted(VALID_PRIORITIES)}")
        return v

    @field_validator("phone")
    @classmethod
    def phone_clean(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned if cleaned else None


class SupportFormResponse(BaseModel):
    ticket_id: str
    message: str
    estimated_response_time: str


# ─── Normalizer ───────────────────────────────────────────────────────────────

def normalize_submission(submission: SupportFormSubmission) -> dict:
    """Convert web form submission into a unified ticket dict for Kafka."""
    return {
        "channel": "web_form",
        "channel_message_id": str(uuid.uuid4()),
        "customer_email": str(submission.email),
        "customer_name": submission.name,
        "customer_phone": submission.phone or "",
        "subject": submission.subject,
        "message": submission.message,
        "category": submission.category,
        "priority": submission.priority,
        "reply_channels": submission.reply_channels,
        "received_at": datetime.now(timezone.utc).isoformat(),
        "metadata": {
            "source": "web_form",
            "form_version": "1.1",
            "reply_channels": submission.reply_channels,
            "phone": submission.phone or "",
        },
    }


async def _dispatch_additional_channels(
    reply_channels: list[str],
    customer_email: str,
    customer_name: str,
    customer_phone: str,
    subject: str,
    response_text: str,
):
    """After agent resolves via web_form, also send reply on email/WhatsApp if requested."""
    import os
    dry_run = os.getenv("DRY_RUN", "true").lower() == "true"

    if "email" in reply_channels:
        try:
            from production.channels.gmail_handler import gmail_handler
            await gmail_handler.send_reply(
                to_email=customer_email,
                subject=f"Re: {subject}",
                body=response_text,
            )
            if dry_run:
                logger.info("[DRY RUN] Would also send email reply to %s", customer_email)
            else:
                logger.info("Also sent email reply to %s", customer_email)
        except Exception as e:
            logger.warning("Additional email dispatch failed: %s", e)

    if "whatsapp" in reply_channels and customer_phone:
        try:
            from production.channels.whatsapp_handler import whatsapp_handler
            from production.agent.formatters import format_for_channel
            wa_text = format_for_channel("whatsapp", response_text, customer_name)
            await whatsapp_handler.send_message(to_phone=customer_phone, body=wa_text)
            if dry_run:
                logger.info("[DRY RUN] Would also send WhatsApp reply to %s", customer_phone)
            else:
                logger.info("Also sent WhatsApp reply to %s", customer_phone)
        except Exception as e:
            logger.warning("Additional WhatsApp dispatch failed: %s", e)


async def _process_in_background(
    ticket_id: str,
    ticket: dict,
    reply_channels: list[str],
    customer_email: str,
    customer_name: str,
    customer_phone: str,
    subject: str,
):
    """Run the agent for a web-form ticket and write the result to _ticket_store."""
    from production.agent.customer_success_agent import handle_ticket
    try:
        result = await handle_ticket(ticket)
        response_text = result.get("output", "")
        _ticket_store[ticket_id] = {
            "status": "resolved" if result["status"] == "ok" else "error",
            "created_at": ticket["received_at"],
            "response_text": response_text,
        }
        if response_text and reply_channels:
            await _dispatch_additional_channels(
                reply_channels=reply_channels,
                customer_email=customer_email,
                customer_name=customer_name,
                customer_phone=customer_phone,
                subject=subject,
                response_text=response_text,
            )
    except Exception as e:
        logger.error("Background ticket processing failed ticket_id=%s error=%s", ticket_id, e)
        _ticket_store[ticket_id] = {
            "status": "error",
            "created_at": ticket.get("received_at", ""),
            "response_text": "",
        }


# ─── Routes ──────────────────────────────────────────────────────────────────
# Note: these are registered in api/main.py which injects the Kafka producer.
# The router functions below are thin — business logic lives in message_processor.

_ticket_store: dict = {}  # In-memory status store for DRY_RUN / local dev
_kafka_producer = None  # Set by main.py via set_producer() after lifespan starts


def set_producer(producer):
    """Called from main.py lifespan after the Kafka producer is ready."""
    global _kafka_producer
    _kafka_producer = producer


def register_routes(kafka_producer=None):
    """Register routes. kafka_producer param kept for backward compat but ignored —
    routes read _kafka_producer module-level ref set by set_producer()."""

    @router.post("/submit", response_model=SupportFormResponse)
    async def submit_support_form(submission: SupportFormSubmission):
        ticket = normalize_submission(submission)
        ticket_id = ticket["channel_message_id"]

        # Mark as processing and return immediately — spec requires fast HTTP response.
        # Agent runs as a background task; client polls GET /support/ticket/{id}.
        _ticket_store[ticket_id] = {"status": "processing", "created_at": ticket["received_at"]}

        # Always start in-process background task (guaranteed path).
        asyncio.create_task(
            _process_in_background(
                ticket_id=ticket_id,
                ticket=ticket,
                reply_channels=submission.reply_channels,
                customer_email=str(submission.email),
                customer_name=submission.name,
                customer_phone=submission.phone or "",
                subject=submission.subject,
            )
        )

        # Also publish to Kafka for audit trail / K8s worker (non-blocking, best-effort).
        if _kafka_producer:
            async def _kafka_audit():
                try:
                    await _kafka_producer.send_ticket(ticket)
                except Exception as e:
                    logger.debug("Kafka audit publish skipped: %s", e)
            asyncio.create_task(_kafka_audit())

        return SupportFormResponse(
            ticket_id=ticket_id,
            message="Your request has been received. Our AI assistant will respond shortly.",
            estimated_response_time="Usually within 5 minutes",
        )

    @router.get("/ticket/{ticket_id}")
    async def get_ticket_status(ticket_id: str):
        # In-memory store has response_text — check it first
        mem = _ticket_store.get(ticket_id)

        # Try DB for authoritative status
        db_row = None
        try:
            from production.database import queries
            pool = await queries._get()
            async with pool.acquire() as conn:
                db_row = await conn.fetchrow(
                    "SELECT status, created_at, resolution_notes FROM tickets WHERE id = $1::uuid",
                    ticket_id,
                )
        except Exception:
            pass

        if mem or db_row:
            status = (db_row["status"] if db_row else None) or (mem or {}).get("status", "open")
            created_at = str(db_row["created_at"]) if db_row else (mem or {}).get("created_at", "")
            response_text = (mem or {}).get("response_text", "")
            return {
                "ticket_id": ticket_id,
                "status": status,
                "created_at": created_at,
                "response_text": response_text,
            }

        raise HTTPException(status_code=404, detail="Ticket not found")

    return router
