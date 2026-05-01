import asyncio, asyncpg, os
from dotenv import load_dotenv
from pathlib import Path
load_dotenv(dotenv_path=Path('.env'), override=True)

async def main():
    conn = await asyncpg.connect(
        host=os.getenv('POSTGRES_HOST','localhost'),
        port=int(os.getenv('POSTGRES_PORT','5432')),
        database=os.getenv('POSTGRES_DB','fte_db'),
        user=os.getenv('POSTGRES_USER','postgres'),
        password=os.getenv('POSTGRES_PASSWORD',''),
    )
    # Check customer_identifiers
    rows = await conn.fetch("""
        SELECT ci.identifier_value as phone, c.email, c.name
        FROM customer_identifiers ci
        JOIN customers c ON c.id = ci.customer_id
        WHERE ci.identifier_type = 'whatsapp'
        ORDER BY c.email
    """)
    print(f"customer_identifiers (phone->email links): {len(rows)}")
    for r in rows:
        print(f"  {r['phone']} -> {r['email']}")
    
    # Check pool customers
    pool_emails = [f"xtest{i:02d}@pingtest.dev" for i in range(1, 16)]
    rows2 = await conn.fetch("""
        SELECT email, name FROM customers
        WHERE email = ANY($1::text[])
        ORDER BY email
    """, pool_emails)
    print(f"\nPool customers in DB: {len(rows2)}")
    for r in rows2:
        print(f"  {r['email']} — {r['name']}")
    
    # Cross-channel detailed
    rows3 = await conn.fetch("""
        SELECT c.email, array_agg(DISTINCT conv.initial_channel) as channels, count(*) as convs
        FROM customers c
        JOIN conversations conv ON conv.customer_id = c.id
        WHERE conv.started_at > '2026-04-30 17:40:00+00'
        GROUP BY c.email
        HAVING COUNT(DISTINCT conv.initial_channel) > 1
        ORDER BY c.email
    """)
    print(f"\nCross-channel customers (2+ channels): {len(rows3)}")
    for r in rows3:
        print(f"  {r['email']}: {r['channels']}")
    
    await conn.close()

asyncio.run(main())
