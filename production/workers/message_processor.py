"""
UnifiedMessageProcessor — Kafka consumer loop.
Reads from fte.tickets.incoming and runs the agent for each ticket.
Implements the full spec flow: resolve_customer -> get_or_create_conversation ->
store_message -> run_agent -> store_response -> publish_metrics.
"""

from dotenv import load_dotenv
load_dotenv(override=True)

import asyncio
import logging
from datetime import datetime, timezone

from production.agent.customer_success_agent import handle_ticket
from production.database import queries
from production.kafka_client import TOPIC_INCOMING, FTEKafkaConsumer, FTEKafkaProducer

logger = logging.getLogger(__name__)


class UnifiedMessageProcessor:
    """Process incoming messages from all channels through the FTE agent."""

    def __init__(self):
        self.consumer = FTEKafkaConsumer(
            topics=[TOPIC_INCOMING],
            group_id="fte-worker",
        )
        self.producer = FTEKafkaProducer()
        self._running = False

    async def start(self):
        await queries.init_pool()
        await self.consumer.start()
        await self.producer.start()
        self._running = True
        logger.info("UnifiedMessageProcessor started")

    async def stop(self):
        self._running = False
        await self.consumer.stop()
        await self.producer.stop()
        await queries.close_pool()
        logger.info("UnifiedMessageProcessor stopped")

    # ── Public entry point ────────────────────────────────────────────────────

    async def process_message(self, topic: str, message: dict):
        """
        Process a single incoming message from any channel.
        Called by the Kafka consumer loop for every message on fte.tickets.incoming.
        handle_ticket() owns all DB record creation (customer, conversation, ticket, messages).
        This method only adds Kafka metrics publishing on top.
        """
        start_time = datetime.now(timezone.utc)
        channel = message.get("channel", "unknown")
        logger.info("Processing message topic=%s channel=%s", topic, channel)

        try:
            result = await handle_ticket(message)
            latency_ms = int(
                (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            )
            agent_output = result.get("output", "")
            escalated = "escalat" in agent_output.lower() if agent_output else False

            try:
                from production.kafka_client import TOPIC_METRICS
                await self.producer.send(TOPIC_METRICS, {
                    "event_type": "message_processed",
                    "channel": channel,
                    "latency_ms": latency_ms,
                    "escalated": escalated,
                    "status": result.get("status"),
                    "recorded_at": datetime.now(timezone.utc).isoformat(),
                })
            except Exception as e:
                logger.warning("Metrics publish failed: %s", e)

            if result["status"] != "ok":
                raise RuntimeError(result.get("error", "agent returned non-ok status"))

            logger.info(
                "Message processed channel=%s latency_ms=%d escalated=%s",
                channel, latency_ms, escalated,
            )

        except Exception as e:
            logger.error("Error processing message channel=%s error=%s", channel, e)
            await self.handle_error(message, e)

    # ── Helper methods ────────────────────────────────────────────────────────

    async def resolve_customer(self, message: dict) -> str:
        """
        Resolve or create a customer record from message identifiers.
        Email is primary key for Gmail/web_form.
        Phone maps to customer_identifiers for WhatsApp.
        """
        pool = await queries._get()
        async with pool.acquire() as conn:
            # Try email first (Gmail and web_form)
            email = message.get("customer_email", "")
            if email and not email.endswith("@whatsapp.placeholder"):
                row = await conn.fetchrow(
                    "SELECT id FROM customers WHERE email = $1", email
                )
                if row:
                    return str(row["id"])

                # Create new customer
                cid = await conn.fetchval(
                    """
                    INSERT INTO customers (email, name)
                    VALUES ($1, $2)
                    ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                    """,
                    email,
                    message.get("customer_name", "Customer"),
                )
                return str(cid)

            # WhatsApp: resolve via customer_identifiers table
            phone = message.get("customer_phone", "")
            if not phone and email.endswith("@whatsapp.placeholder"):
                phone = email.replace("@whatsapp.placeholder", "")
                # Strip non-numeric for lookup
                import re
                phone = re.sub(r"[^0-9+]", "", phone)

            if phone:
                row = await conn.fetchrow(
                    """
                    SELECT customer_id FROM customer_identifiers
                    WHERE identifier_type = 'whatsapp' AND identifier_value = $1
                    """,
                    phone,
                )
                if row:
                    return str(row["customer_id"])

                # Create new WhatsApp customer
                placeholder_email = f"{re.sub(r'[^0-9]', '', phone)}@whatsapp.placeholder"
                cid = await conn.fetchval(
                    """
                    INSERT INTO customers (email, name, phone)
                    VALUES ($1, $2, $3)
                    ON CONFLICT (email) DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                    """,
                    placeholder_email,
                    message.get("customer_name", "WhatsApp User"),
                    phone,
                )
                await conn.execute(
                    """
                    INSERT INTO customer_identifiers
                        (customer_id, identifier_type, identifier_value)
                    VALUES ($1, 'whatsapp', $2)
                    ON CONFLICT (identifier_type, identifier_value) DO NOTHING
                    """,
                    cid, phone,
                )
                return str(cid)

        raise ValueError(f"Could not resolve customer from message: {message}")

    async def get_or_create_conversation(
        self, customer_id: str, channel: str, message: dict
    ) -> str:
        """
        Return the active conversation for this customer (within last 24 hours)
        or create a new one. Cross-channel: any active conversation counts.
        """
        pool = await queries._get()
        async with pool.acquire() as conn:
            active = await conn.fetchrow(
                """
                SELECT id FROM conversations
                WHERE customer_id = $1::uuid
                  AND status = 'active'
                  AND started_at > NOW() - INTERVAL '24 hours'
                ORDER BY started_at DESC
                LIMIT 1
                """,
                customer_id,
            )
            if active:
                return str(active["id"])

            conv_id = await conn.fetchval(
                """
                INSERT INTO conversations (customer_id, initial_channel, status)
                VALUES ($1::uuid, $2, 'active')
                RETURNING id
                """,
                customer_id, channel,
            )
            return str(conv_id)

    async def store_message(
        self,
        conversation_id: str,
        channel: str,
        direction: str,
        role: str,
        content: str,
        channel_message_id: str | None = None,
        latency_ms: int | None = None,
    ):
        """Insert a message row into the messages table."""
        pool = await queries._get()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO messages
                    (conversation_id, channel, direction, role, content,
                     channel_message_id, latency_ms)
                VALUES ($1::uuid, $2, $3, $4, $5, $6, $7)
                """,
                conversation_id, channel, direction, role, content,
                channel_message_id, latency_ms,
            )

    async def load_conversation_history(self, conversation_id: str) -> list[dict]:
        """Load all messages for a conversation ordered by time."""
        pool = await queries._get()
        async with pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT channel, direction, role, content, created_at
                FROM messages
                WHERE conversation_id = $1::uuid
                ORDER BY created_at ASC
                """,
                conversation_id,
            )
            return [dict(r) for r in rows]

    async def handle_error(self, message: dict, error: Exception):
        """
        Send an apology response via the original channel and publish
        the failed message to the dead-letter queue.
        """
        channel = message.get("channel", "unknown")
        apology = (
            "I'm sorry, I'm having trouble processing your request right now. "
            "A human agent will follow up with you shortly."
        )

        try:
            if channel == "email":
                from production.channels.gmail_handler import gmail_handler
                await gmail_handler.send_reply(
                    to_email=message.get("customer_email", ""),
                    subject=f"Re: {message.get('subject', 'Support Request')}",
                    body=apology,
                )
            elif channel == "whatsapp":
                from production.channels.whatsapp_handler import whatsapp_handler
                phone = message.get("customer_phone") or message.get(
                    "customer_email", ""
                ).replace("@whatsapp.placeholder", "")
                if phone:
                    await whatsapp_handler.send_message(to_phone=phone, body=apology)
        except Exception as send_err:
            logger.error("Failed to send error apology: %s", send_err)

        # Publish to dead-letter queue
        try:
            await self.producer.send_dlq(message, str(error))
        except Exception as dlq_err:
            logger.error("DLQ publish failed: %s", dlq_err)

    # ── Kafka consumer loop ───────────────────────────────────────────────────

    async def run(self):
        """Main consumer loop — wraps process_message to match consume(handler) signature."""
        async def _handler(msg: dict):
            await self.process_message(TOPIC_INCOMING, msg)

        await self.consumer.consume(_handler)


# ── Standalone entry point ────────────────────────────────────────────────────

async def run_worker():
    processor = UnifiedMessageProcessor()
    await processor.start()
    try:
        await processor.run()
    finally:
        await processor.stop()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker())
