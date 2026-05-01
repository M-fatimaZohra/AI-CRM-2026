"""
MetricsCollector — background task that publishes per-channel stats to Kafka every 60s.
Started by FastAPI lifespan alongside the API server.
"""

from dotenv import load_dotenv
load_dotenv(override=True)

import asyncio
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 60


async def collect_and_publish(kafka_producer=None):
    """Query DB for channel stats and publish to Kafka fte.metrics topic."""
    from production.database import queries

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
                    COUNT(*) FILTER (WHERE status = 'open') AS open,
                    ROUND(AVG(EXTRACT(EPOCH FROM (resolved_at - created_at)))::numeric, 2) AS avg_resolution_secs
                FROM tickets
                GROUP BY source_channel
                """
            )

        from decimal import Decimal
        snapshot = {
            "recorded_at": datetime.now(timezone.utc).isoformat(),
            "channels": [
                {k: float(v) if isinstance(v, Decimal) else v for k, v in dict(r).items()}
                for r in rows
            ],
        }

        if kafka_producer:
            try:
                from production.kafka_client import TOPIC_METRICS
                await kafka_producer.send(TOPIC_METRICS, snapshot)
                logger.debug("Metrics published to %s: %d channels", TOPIC_METRICS, len(rows))
            except Exception as e:
                logger.warning("Kafka metrics publish failed: %s", e)
        else:
            logger.debug("Metrics snapshot (no Kafka): %s", snapshot)

        # Also record per-channel totals into agent_metrics table
        for row in rows:
            await queries.record_metric(
                name="ticket_total",
                value=float(row["total"]),
                channel=row["source_channel"],
            )
            if row["resolved"]:
                await queries.record_metric(
                    name="ticket_resolved",
                    value=float(row["resolved"]),
                    channel=row["source_channel"],
                )

    except Exception as e:
        logger.error("Metrics collection failed: %s", e)


async def run_metrics_collector(kafka_producer=None):
    """Long-running loop — call this as an asyncio background task."""
    logger.info("MetricsCollector started (interval=%ds)", INTERVAL_SECONDS)
    while True:
        await asyncio.sleep(INTERVAL_SECONDS)
        await collect_and_publish(kafka_producer)
