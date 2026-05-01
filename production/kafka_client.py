"""
Kafka producer and consumer wrappers for the FTE event bus.

Topics:
    fte.tickets.incoming   — all inbound tickets from all channels
    fte.tickets.escalated  — escalation events
    fte.responses.sent     — outbound message log
    fte.dlq                — dead letter queue
"""

import json
import logging
import os
from typing import AsyncIterator, Callable

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer

logger = logging.getLogger(__name__)

BOOTSTRAP = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")

TOPIC_INCOMING = "fte.tickets.incoming"
TOPIC_ESCALATED = "fte.tickets.escalated"
TOPIC_RESPONSES = "fte.responses.sent"
TOPIC_DLQ = "fte.dlq"
TOPIC_METRICS = "fte.metrics"

TOPICS = {
    "incoming": TOPIC_INCOMING,
    "escalated": TOPIC_ESCALATED,
    "responses": TOPIC_RESPONSES,
    "metrics": TOPIC_METRICS,
    "dlq": TOPIC_DLQ,
}


class FTEKafkaProducer:
    def __init__(self):
        self._producer: AIOKafkaProducer | None = None

    async def start(self):
        self._producer = AIOKafkaProducer(
            bootstrap_servers=BOOTSTRAP,
            value_serializer=lambda v: json.dumps(v).encode(),
        )
        await self._producer.start()
        logger.info("Kafka producer started")

    async def stop(self):
        if self._producer:
            await self._producer.stop()

    async def send(self, topic: str, value: dict, key: str | None = None):
        if not self._producer:
            raise RuntimeError("Producer not started — call start() first")
        key_bytes = key.encode() if key else None
        await self._producer.send_and_wait(topic, value=value, key=key_bytes)
        logger.debug("Kafka send topic=%s key=%s", topic, key)

    async def send_ticket(self, ticket: dict):
        await self.send(TOPIC_INCOMING, ticket, key=ticket.get("customer_email"))

    async def send_escalation(self, event: dict):
        await self.send(TOPIC_ESCALATED, event)

    async def send_response_log(self, event: dict):
        await self.send(TOPIC_RESPONSES, event)

    async def send_dlq(self, failed_message: dict, error: str):
        await self.send(TOPIC_DLQ, {"original": failed_message, "error": error})


class FTEKafkaConsumer:
    def __init__(self, topics: list[str], group_id: str = "fte-worker"):
        self._topics = topics
        self._group_id = group_id
        self._consumer: AIOKafkaConsumer | None = None

    async def start(self):
        self._consumer = AIOKafkaConsumer(
            *self._topics,
            bootstrap_servers=BOOTSTRAP,
            group_id=self._group_id,
            value_deserializer=lambda v: json.loads(v.decode()),
            auto_offset_reset="earliest",
            enable_auto_commit=False,
        )
        await self._consumer.start()
        logger.info("Kafka consumer started topics=%s group=%s", self._topics, self._group_id)

    async def stop(self):
        if self._consumer:
            await self._consumer.stop()

    async def consume(self, handler: Callable[[dict], None]):
        """Consume messages and call handler for each. Commits only on success."""
        if not self._consumer:
            raise RuntimeError("Consumer not started — call start() first")

        async for msg in self._consumer:
            try:
                await handler(msg.value)
                await self._consumer.commit()
            except Exception as e:
                logger.error("Message processing failed topic=%s error=%s", msg.topic, e)
                # Leave offset uncommitted — message will be redelivered
