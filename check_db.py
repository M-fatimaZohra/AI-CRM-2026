import asyncio, asyncpg, os, sys
sys.path.insert(0, '.')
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
    rows = await conn.fetch("""
        SELECT source_channel, status, COUNT(*) as cnt
        FROM tickets WHERE created_at > '2026-04-30 17:40:00+00'
        GROUP BY source_channel, status ORDER BY source_channel, status
    """)
    for r in rows:
        print(f'{r["source_channel"]:15} {r["status"]:12} {r["cnt"]}')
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
    print(f'Cross-channel customers: {cc}')
    await conn.close()

asyncio.run(main())
