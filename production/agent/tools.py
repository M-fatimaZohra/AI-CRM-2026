"""
Production tools — @function_tool wrappers with Pydantic validation.
All DB calls go through the shared asyncpg pool from production.database.queries.
"""

import json
import logging
import os
from contextvars import ContextVar
from typing import Optional

# Child tasks inherit _request_token via context copy (read-only).
# send_response writes the formatted reply into _response_store[token].
# handle_ticket reads and pops it after Runner.run() finishes.
_request_token: ContextVar[str] = ContextVar("_request_token", default="")
_response_store: dict[str, str] = {}

from agents import function_tool
from openai import AsyncOpenAI
from pydantic import BaseModel

from production.agent.formatters import format_for_channel
from production.database import queries

logger = logging.getLogger(__name__)

DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
EMBED_MODEL = "text-embedding-3-small"
KB_THRESHOLD = 0.35

_openai: AsyncOpenAI | None = None

# In-process embedding cache — avoids re-embedding identical KB queries
# (e.g. "reset password" asked by 50 customers = 1 API call, not 50).
# FIFO eviction keeps memory bounded; 500 entries ≈ 1.5 MB.
_embed_cache: dict[str, list[float]] = {}
_EMBED_CACHE_MAX = 500


def _get_openai() -> AsyncOpenAI:
    global _openai
    if _openai is None:
        _openai = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _openai


async def _embed(text: str) -> list[float]:
    if text in _embed_cache:
        return _embed_cache[text]
    resp = await _get_openai().embeddings.create(model=EMBED_MODEL, input=text)
    vec = resp.data[0].embedding
    if len(_embed_cache) >= _EMBED_CACHE_MAX:
        _embed_cache.pop(next(iter(_embed_cache)))
    _embed_cache[text] = vec
    return vec


# ─── Tool Input Schemas ───────────────────────────────────────────────────────

class CreateTicketInput(BaseModel):
    customer_email: str
    customer_name: str
    channel: str
    subject: str
    message: str
    customer_phone: Optional[str] = ""


class GetHistoryInput(BaseModel):
    customer_email: str


class SearchKBInput(BaseModel):
    query: str
    max_results: int = 3


class EscalateInput(BaseModel):
    reason: str
    to: str
    ticket_id: Optional[str] = None


class SendResponseInput(BaseModel):
    channel: str
    message: str
    customer_email: str
    customer_name: Optional[str] = ""
    ticket_id: Optional[str] = None


class SentimentInput(BaseModel):
    message: str


# ─── Sentiment helpers ────────────────────────────────────────────────────────

_HOSTILE_KEYWORDS = {"ridiculous", "useless", "terrible", "stupid", "idiot", "hate",
                     "awful", "garbage", "scam", "lawsuit", "sue", "lawyer", "attorney",
                     "legal", "court", "fraud", "liar", "incompetent", "disgusting"}

def _keyword_sentiment(message: str) -> dict:
    """Fallback heuristic — used when OpenAI call fails."""
    text = message.strip()
    caps_ratio = sum(1 for c in text if c.isupper()) / max(len(text), 1)
    words = set(text.lower().split())
    hits = words & _HOSTILE_KEYWORDS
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
    return {"score": score, "label": label, "escalate": score < 0.3, "method": "keyword_fallback"}


# ─── Tools ───────────────────────────────────────────────────────────────────

@function_tool
async def analyze_sentiment(input: SentimentInput) -> str:
    """Call on EVERY message BEFORE create_ticket. Returns score 0.0 (hostile) to 1.0 (positive).
    Score < 0.3 means escalate immediately with reason 'negative_sentiment'."""
    # Fast-path: if keyword heuristic is already highly confident (multiple hostile
    # keywords and/or heavy caps → score ≤ 0.10), the LLM would agree — skip the call.
    kw = _keyword_sentiment(input.message)
    if kw["score"] <= 0.10:
        return json.dumps(kw)

    try:
        resp = await _get_openai().chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a sentiment analyzer. Return ONLY valid JSON with exactly two keys: "
                        "'score' (float 0.0 to 1.0, where 0.0=hostile and 1.0=very positive) and "
                        "'label' (one of: positive, neutral, negative, hostile)."
                    ),
                },
                {"role": "user", "content": f"Analyze sentiment:\n\n{input.message}"},
            ],
            response_format={"type": "json_object"},
            max_tokens=40,
        )
        data = json.loads(resp.choices[0].message.content)
        score = round(float(data.get("score", 0.5)), 2)
        label = data.get("label", "neutral")
        result = {"score": score, "label": label, "escalate": score < 0.3, "method": "llm"}
    except Exception as e:
        logger.warning("analyze_sentiment LLM call failed, using keyword fallback: %s", e)
        result = _keyword_sentiment(input.message)
    return json.dumps(result)


@function_tool
async def create_ticket(input: CreateTicketInput) -> str:
    """ALWAYS call FIRST. Creates a CRM ticket and customer record. Returns ticket_id."""
    try:
        result = await queries.create_ticket(
            email=input.customer_email,
            name=input.customer_name,
            channel=input.channel,
            subject=input.subject,
            message=input.message,
            phone=input.customer_phone or None,
        )
        return json.dumps(result)
    except Exception as e:
        logger.error("create_ticket failed: %s", e)
        return json.dumps({"error": str(e)})


@function_tool
async def get_customer_history(input: GetHistoryInput) -> str:
    """ALWAYS call SECOND. Returns prior tickets and conversation history for context."""
    try:
        history = await queries.get_customer_history(email=input.customer_email)
        if not history:
            return "No prior contact found for this customer."
        return json.dumps(history, default=str)
    except Exception as e:
        logger.error("get_customer_history failed: %s", e)
        return "No history available."


@function_tool
async def search_knowledge_base(input: SearchKBInput) -> str:
    """Search PingNest product documentation. Call BEFORE escalating for knowledge_gap."""
    try:
        vec = await _embed(input.query)
        vec_str = "[" + ",".join(str(v) for v in vec) + "]"
        results = await queries.search_kb(vec_str, input.max_results, KB_THRESHOLD)

        if not results:
            return "No relevant documentation found for this query."

        parts = []
        for r in results:
            score = r["similarity"]
            note = "Good match — use this answer." if score >= KB_THRESHOLD else "Weak match."
            parts.append(f"[{note} score={score:.2f}]\n**{r['title']}**\n{r['content']}")
        return "\n\n---\n\n".join(parts)
    except Exception as e:
        logger.error("search_knowledge_base failed: %s", e)
        return "Knowledge base temporarily unavailable."


@function_tool
async def escalate_to_human(input: EscalateInput) -> str:
    """Escalate ticket to human agent. Use when hard escalation triggers are met."""
    try:
        if input.ticket_id:
            await queries.escalate_ticket(
                ticket_id=input.ticket_id,
                reason=input.reason,
                assigned_to=input.to,
            )
        logger.info("Escalated ticket=%s reason=%s to=%s", input.ticket_id, input.reason, input.to)
        return f"Escalated to {input.to} — reason: {input.reason}"
    except Exception as e:
        logger.error("escalate_to_human failed: %s", e)
        return f"Escalated to {input.to} — reason: {input.reason}"


@function_tool
async def send_response(input: SendResponseInput) -> str:
    """ALWAYS call LAST. Sends formatted response to customer via the correct channel."""
    formatted = format_for_channel(
        channel=input.channel,
        text=input.message,
        customer_name=input.customer_name or "",
    )

    token = _request_token.get()
    if token:
        _response_store[token] = formatted

    if DRY_RUN:
        border = "-" * 60
        print(f"\n{border}")
        print(f"[DRY RUN] {input.channel.upper()} -> {input.customer_name} <{input.customer_email}>")
        print(f"({len(formatted)} chars)")
        print(formatted)
        print(border)
    else:
        try:
            if input.channel == "email":
                from production.channels.gmail_handler import gmail_handler
                subject = f"Re: Support Request"
                await gmail_handler.send_reply(
                    to_email=input.customer_email,
                    subject=subject,
                    body=formatted,
                )
            elif input.channel == "whatsapp":
                from production.channels.whatsapp_handler import whatsapp_handler
                phone = input.customer_email.replace("@whatsapp.placeholder", "")
                await whatsapp_handler.send_message(to_phone=phone, body=formatted)
        except Exception as e:
            logger.error("send_response channel dispatch failed channel=%s error=%s", input.channel, e)

    if input.ticket_id:
        try:
            await queries.resolve_ticket(input.ticket_id)
            await queries.log_message(
                ticket_id=input.ticket_id,
                channel=input.channel,
                direction="outbound",
                role="agent",
                content=formatted,
            )
        except Exception as e:
            logger.error("send_response DB write failed: %s", e)

    return f"Response sent via {input.channel} ({len(formatted)} chars)"
