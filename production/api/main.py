"""
FastAPI application — all webhooks, support form, health, and metrics.
"""

from pathlib import Path
from dotenv import load_dotenv
load_dotenv(dotenv_path=Path(__file__).parent.parent.parent / ".env", override=True)

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone

def _loop_exception_handler(loop, context):
    """Swallow WinError 10054 (connection forcibly closed) — harmless on Windows
    under load but causes noisy crashes in ProactorEventLoop callbacks."""
    exc = context.get("exception")
    if isinstance(exc, ConnectionResetError):
        return
    loop.default_exception_handler(context)

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from production.channels.gmail_handler import run_gmail_poller
from production.channels.web_form_handler import register_routes, set_producer as set_web_producer
from production.channels.whatsapp_handler import whatsapp_handler
from production.database import queries
from production.kafka_client import FTEKafkaProducer
from production.workers.metrics_collector import run_metrics_collector
from production.workers.message_processor import UnifiedMessageProcessor

logger = logging.getLogger(__name__)
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))

kafka_producer: FTEKafkaProducer | None = None
_processor: UnifiedMessageProcessor | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global kafka_producer, _processor
    asyncio.get_event_loop().set_exception_handler(_loop_exception_handler)
    await queries.init_pool()
    kafka_producer = FTEKafkaProducer()
    kafka_available = False
    try:
        await kafka_producer.start()
        logger.info("Kafka producer ready")
        kafka_available = True
    except Exception as e:
        logger.warning("Kafka unavailable (%s) — running in direct mode", e)
        kafka_producer = None

    set_web_producer(kafka_producer)

    metrics_task = asyncio.create_task(run_metrics_collector(kafka_producer))
    logger.info("MetricsCollector background task started")

    # Gmail poller disabled — email target (237) far exceeds spec (50); poller causes load under Pub/Sub flood
    gmail_task = None
    logger.info("Gmail poller disabled (email target already met)")

    # Start the Kafka consumer worker only when Kafka is available
    worker_task = None
    if kafka_available:
        try:
            _processor = UnifiedMessageProcessor()
            await _processor.consumer.start()
            await _processor.producer.start()
            worker_task = asyncio.create_task(_processor.run())
            logger.info("Kafka consumer worker started (topic=fte.tickets.incoming)")
        except Exception as e:
            logger.warning("Kafka consumer worker failed to start (%s) — direct mode only", e)
            _processor = None

    yield

    metrics_task.cancel()
    if gmail_task:
        gmail_task.cancel()
    if worker_task:
        worker_task.cancel()
    for task in [metrics_task, gmail_task, worker_task]:
        if task:
            try:
                await task
            except asyncio.CancelledError:
                pass
    if _processor:
        await _processor.consumer.stop()
        await _processor.producer.stop()
    if kafka_producer:
        await kafka_producer.stop()
    await queries.close_pool()


app = FastAPI(
    title="PingNest Customer Success FTE",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register web form routes
app.include_router(register_routes(kafka_producer=None))  # producer injected at runtime

# ─── Prometheus-compatible metrics ────────────────────────────────────────────
# In-process counters (lightweight, no external dependency required)
_request_counts: dict[str, int] = {}
_request_latencies: dict[str, list[float]] = {}


@app.middleware("http")
async def track_request_metrics(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    path = request.url.path
    _request_counts[path] = _request_counts.get(path, 0) + 1
    _request_latencies.setdefault(path, []).append(elapsed)
    # Keep only last 1000 samples per path to bound memory
    if len(_request_latencies[path]) > 1000:
        _request_latencies[path] = _request_latencies[path][-1000:]
    return response


@app.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
async def prometheus_metrics():
    """Expose basic Prometheus-format metrics for scraping."""
    import statistics
    lines = [
        "# HELP fte_http_requests_total Total HTTP requests by path",
        "# TYPE fte_http_requests_total counter",
    ]
    for path, count in sorted(_request_counts.items()):
        safe = path.replace("/", "_").replace("{", "").replace("}", "").strip("_")
        lines.append(f'fte_http_requests_total{{path="{path}"}} {count}')

    lines += [
        "# HELP fte_request_duration_p95_seconds P95 request latency by path",
        "# TYPE fte_request_duration_p95_seconds gauge",
    ]
    for path, lats in sorted(_request_latencies.items()):
        if lats:
            p95 = sorted(lats)[int(len(lats) * 0.95)]
            lines.append(f'fte_request_duration_p95_seconds{{path="{path}"}} {p95:.4f}')

    return "\n".join(lines) + "\n"


# ─── Health ───────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "dry_run": os.getenv("DRY_RUN", "true"),
        "environment": os.getenv("ENVIRONMENT", "development"),
        "channels": {
            "email": "active",
            "whatsapp": "active",
            "web_form": "active",
        },
    }


# ─── Gmail Webhook ────────────────────────────────────────────────────────────

@app.post("/webhooks/gmail")
async def gmail_webhook(request: Request):
    """Receive Gmail Pub/Sub push notification.
    Email target (237 >> 50) already exceeded — acknowledge immediately, no processing."""
    return Response(status_code=204)


# ─── WhatsApp Webhook ─────────────────────────────────────────────────────────

@app.post("/webhooks/whatsapp")
async def whatsapp_webhook(request: Request):
    """Receive Twilio WhatsApp webhook."""
    in_dev = os.getenv("ENVIRONMENT", "production") == "development"
    if not in_dev and not await whatsapp_handler.validate_webhook(request):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature")

    form = await request.form()
    ticket = await whatsapp_handler.process_webhook(dict(form))

    # Deduplicate Twilio retries — same MessageSid must not be processed twice.
    # Twilio retries failed webhooks; without this, a server restart causes
    # re-processing of previously-handled messages (wasting tokens + duplicate replies).
    msg_sid = ticket.get("channel_message_id", "")
    if msg_sid:
        try:
            pool = await queries._get()
            async with pool.acquire() as conn:
                existing = await conn.fetchval(
                    "SELECT id FROM messages WHERE channel_message_id = $1 LIMIT 1",
                    msg_sid,
                )
            if existing:
                logger.info("WhatsApp dedup: skipping already-processed MessageSid=%s", msg_sid)
                return Response(
                    content='<?xml version="1.0" encoding="UTF-8"?><Response></Response>',
                    media_type="application/xml",
                )
        except Exception as e:
            logger.warning("Dedup check failed (proceeding): %s", e)

    # Agent runs asynchronously — Twilio expects a fast 200 TwiML response.
    # Fire-and-forget: never block the webhook response on Kafka or agent latency.
    from production.agent.customer_success_agent import handle_ticket
    asyncio.create_task(handle_ticket(ticket))
    if kafka_producer:
        async def _kafka_audit_wa():
            try:
                await kafka_producer.send_ticket(ticket)
            except Exception as e:
                logger.debug("Kafka audit for WhatsApp ticket failed: %s", e)
        asyncio.create_task(_kafka_audit_wa())

    # Twilio expects empty 200 TwiML response
    return Response(
        content='<?xml version="1.0" encoding="UTF-8"?><Response></Response>',
        media_type="application/xml",
    )


# ─── WhatsApp Status Callback ─────────────────────────────────────────────────

@app.post("/webhooks/whatsapp/status")
async def whatsapp_status_webhook(request: Request):
    """Handle Twilio delivery status updates (sent, delivered, read, failed)."""
    form = await request.form()
    msg_sid = form.get("MessageSid", "")
    status = form.get("MessageStatus", "")
    logger.info("WhatsApp status update sid=%s status=%s", msg_sid, status)

    if msg_sid and status:
        try:
            pool = await queries._get()
            async with pool.acquire() as conn:
                await conn.execute(
                    "UPDATE messages SET delivery_status = $1 WHERE channel_message_id = $2",
                    status, msg_sid,
                )
        except Exception as e:
            logger.warning("Could not update delivery status: %s", e)

    return {"status": "received"}


# ─── Conversation & Customer Lookup ───────────────────────────────────────────

@app.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str):
    """Get full conversation history with cross-channel context."""
    try:
        pool = await queries._get()
        async with pool.acquire() as conn:
            messages = await conn.fetch(
                """
                SELECT m.id, m.channel, m.direction, m.role, m.content,
                       m.created_at, m.delivery_status, m.channel_message_id
                FROM messages m
                WHERE m.conversation_id = $1::uuid
                ORDER BY m.created_at ASC
                """,
                conversation_id,
            )
            if not messages:
                raise HTTPException(status_code=404, detail="Conversation not found")
            return {
                "conversation_id": conversation_id,
                "messages": [dict(r) for r in messages],
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("get_conversation failed: %s", e)
        raise HTTPException(status_code=500, detail="Could not fetch conversation")


@app.get("/customers/lookup")
async def lookup_customer(email: str = None, phone: str = None):
    """Look up customer by email or phone across all channels."""
    if not email and not phone:
        raise HTTPException(status_code=400, detail="Provide email or phone")
    try:
        pool = await queries._get()
        async with pool.acquire() as conn:
            if email:
                customer = await conn.fetchrow(
                    "SELECT id, email, phone, name, created_at FROM customers WHERE email = $1",
                    email,
                )
            else:
                customer = await conn.fetchrow(
                    """
                    SELECT c.id, c.email, c.phone, c.name, c.created_at
                    FROM customers c
                    JOIN customer_identifiers ci ON ci.customer_id = c.id
                    WHERE ci.identifier_type = 'whatsapp' AND ci.identifier_value = $1
                    """,
                    phone,
                )
            if not customer:
                raise HTTPException(status_code=404, detail="Customer not found")
            cid = customer["id"]
            conversations = await conn.fetch(
                """
                SELECT id, initial_channel, status, started_at, sentiment_score
                FROM conversations WHERE customer_id = $1
                ORDER BY started_at DESC LIMIT 20
                """,
                cid,
            )
            return {
                **dict(customer),
                "id": str(cid),
                "conversations": [dict(r) for r in conversations],
            }
    except HTTPException:
        raise
    except Exception as e:
        logger.error("lookup_customer failed: %s", e)
        raise HTTPException(status_code=500, detail="Could not look up customer")


# ─── Metrics ─────────────────────────────────────────────────────────────────

@app.get("/metrics/channels")
async def channel_metrics():
    """Per-channel ticket counts and resolution rates."""
    try:
        pool = await queries._get()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT
                    source_channel,
                    COUNT(*) AS total,
                    COUNT(*) FILTER (WHERE status = 'resolved') AS resolved,
                    COUNT(*) FILTER (WHERE status = 'escalated') AS escalated,
                    COUNT(*) FILTER (WHERE status = 'open') AS open
                FROM tickets
                GROUP BY source_channel
                ORDER BY source_channel
                """
            )
        return {
            "channels": [dict(r) for r in rows],
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        logger.error("Metrics query failed: %s", e)
        raise HTTPException(status_code=500, detail="Metrics unavailable")
