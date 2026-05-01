"""
One-shot repair: merge WhatsApp placeholder customers into real pool customers.

Pool phone +12025550101 should map to xtest01@pingtest.dev, etc.
Currently they map to placeholder customers (12025550101@whatsapp.placeholder).

This script:
1. For each pool (real_email, phone) pair:
   - Finds the placeholder customer created by WhatsApp (phone@whatsapp.placeholder)
   - Moves all their conversations + tickets + messages to the real customer_id
   - Updates customer_identifiers to point to the real customer
   - Deletes the placeholder customer row
2. Ensures future WhatsApp messages resolve correctly via customer_identifiers
"""

import asyncio
import asyncpg
import os
from dotenv import load_dotenv
from pathlib import Path

load_dotenv(dotenv_path=Path(".env"), override=True)

POOL = [
    ("xtest01@pingtest.dev", "+12025550101"),
    ("xtest02@pingtest.dev", "+12025550102"),
    ("xtest03@pingtest.dev", "+12025550103"),
    ("xtest04@pingtest.dev", "+12025550104"),
    ("xtest05@pingtest.dev", "+12025550105"),
    ("xtest06@pingtest.dev", "+12025550106"),
    ("xtest07@pingtest.dev", "+12025550107"),
    ("xtest08@pingtest.dev", "+12025550108"),
    ("xtest09@pingtest.dev", "+12025550109"),
    ("xtest10@pingtest.dev", "+12025550110"),
    ("xtest11@pingtest.dev", "+12025550111"),
    ("xtest12@pingtest.dev", "+12025550112"),
    ("xtest13@pingtest.dev", "+12025550113"),
    ("xtest14@pingtest.dev", "+12025550114"),
    ("xtest15@pingtest.dev", "+12025550115"),
]


async def main():
    conn = await asyncpg.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "fte_db"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
    )

    merged = 0
    for real_email, phone in POOL:
        phone_digits = phone.lstrip("+")
        placeholder_email = f"{phone_digits}@whatsapp.placeholder"

        real = await conn.fetchrow("SELECT id FROM customers WHERE email = $1", real_email)
        placeholder = await conn.fetchrow("SELECT id FROM customers WHERE email = $1", placeholder_email)

        if not real:
            print(f"SKIP {real_email}: no real customer in DB yet")
            continue

        real_id = real["id"]

        # Ensure phone→real_email link exists in customer_identifiers
        await conn.execute(
            """
            INSERT INTO customer_identifiers (customer_id, identifier_type, identifier_value)
            VALUES ($1, 'whatsapp', $2)
            ON CONFLICT (identifier_type, identifier_value) DO UPDATE SET customer_id = EXCLUDED.customer_id
            """,
            real_id, phone,
        )

        if not placeholder:
            print(f"OK   {real_email} <- phone linked (no placeholder to merge)")
            continue

        placeholder_id = placeholder["id"]
        if placeholder_id == real_id:
            print(f"OK   {real_email}: already same customer")
            continue

        # Move conversations from placeholder to real customer
        c = await conn.execute(
            "UPDATE conversations SET customer_id = $1 WHERE customer_id = $2",
            real_id, placeholder_id,
        )
        # Move tickets
        t = await conn.execute(
            "UPDATE tickets SET customer_id = $1 WHERE customer_id = $2",
            real_id, placeholder_id,
        )
        # Remove old customer_identifiers for placeholder (already updated above)
        await conn.execute(
            "DELETE FROM customer_identifiers WHERE customer_id = $1",
            placeholder_id,
        )
        # Delete placeholder customer (FK cascade should handle messages via conversations)
        await conn.execute(
            "DELETE FROM customers WHERE id = $1",
            placeholder_id,
        )

        print(f"MERGED {placeholder_email} -> {real_email}: {c} convs, {t} tickets")
        merged += 1

    print(f"\nDone — {merged} placeholder customers merged into real pool customers")

    # Final cross-channel count
    cc = await conn.fetchval("""
        SELECT COUNT(DISTINCT customer_id)
        FROM conversations
        WHERE customer_id IN (
            SELECT customer_id FROM conversations
            WHERE started_at > '2026-04-30 17:40:00+00'
            GROUP BY customer_id HAVING COUNT(DISTINCT initial_channel) > 1
        )
        AND started_at > '2026-04-30 17:40:00+00'
    """)
    print(f"Cross-channel customers now: {cc}")
    await conn.close()


asyncio.run(main())
