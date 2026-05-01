"""
Seed the pgvector knowledge_base from ALL context files.

Sources seeded:
  - context/product-docs.md   (FAQ, how-to, troubleshooting)
  - context/company-profile.md (plans, SLA, integrations, team)

Run once before incubation (idempotent — safe to re-run):
    uv run python incubation/seed_knowledge_base.py
"""

import asyncio
import os
from pathlib import Path

import asyncpg
from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()

DB_DSN = (
    f"postgresql://{os.getenv('POSTGRES_USER', 'postgres')}"
    f":{os.getenv('POSTGRES_PASSWORD', 'fte_dev_pass')}"
    f"@{os.getenv('POSTGRES_HOST', 'localhost')}"
    f":{os.getenv('POSTGRES_PORT', '5432')}"
    f"/{os.getenv('POSTGRES_DB', 'fte_db')}"
)

EMBED_MODEL = "text-embedding-3-small"
CHUNK_MIN_CHARS = 80

CONTEXT_DIR = Path(__file__).parent.parent / "context"

# Files to seed and their category prefixes
SOURCES = [
    ("product-docs.md",    "docs"),
    ("company-profile.md", "profile"),
]


def chunk_markdown(text: str, source_label: str) -> list[dict]:
    """
    Split markdown into semantic chunks.
    - ## header  → new section, flush previous
    - ### header → new Q&A block, flush previous
    - Tables and bullet lists stay with their nearest header
    """
    chunks = []
    current_section = source_label
    current_lines: list[str] = []

    def flush(section: str, lines: list[str]):
        content = "\n".join(lines).strip()
        if len(content) >= CHUNK_MIN_CHARS:
            chunks.append({"section": section, "content": content})

    for line in text.splitlines():
        if line.startswith("## "):
            flush(current_section, current_lines)
            current_section = line.lstrip("# ").strip()
            current_lines = []
        elif line.startswith("### "):
            flush(current_section, current_lines)
            current_lines = [line]
        else:
            current_lines.append(line)

    flush(current_section, current_lines)
    return chunks


async def embed_batch(client: AsyncOpenAI, texts: list[str]) -> list[list[float]]:
    response = await client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [item.embedding for item in response.data]


async def main():
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    conn = await asyncpg.connect(DB_DSN)
    await conn.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # Clear all previously seeded KB entries
    deleted = await conn.execute(
        "DELETE FROM knowledge_base WHERE category LIKE 'docs_%' OR category LIKE 'profile_%'"
    )
    print(f"Cleared old KB entries: {deleted}")

    total_inserted = 0

    for filename, prefix in SOURCES:
        path = CONTEXT_DIR / filename
        if not path.exists():
            print(f"  SKIP {filename} — file not found")
            continue

        print(f"\nProcessing {filename}...")
        raw = path.read_text(encoding="utf-8")
        chunks = chunk_markdown(raw, filename)
        print(f"  {len(chunks)} chunks extracted")

        # Embed in batches of 20
        all_embeddings: list[list[float]] = []
        batch_size = 20
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i: i + batch_size]
            vecs = await embed_batch(client, [c["content"] for c in batch])
            all_embeddings.extend(vecs)
            print(f"  Embedded {min(i + batch_size, len(chunks))}/{len(chunks)}")

        # Insert
        for chunk, vec in zip(chunks, all_embeddings):
            vec_str = "[" + ",".join(str(v) for v in vec) + "]"
            category = prefix + "_" + chunk["section"].lower().replace(" ", "_")[:70]
            await conn.execute(
                """
                INSERT INTO knowledge_base (title, content, embedding, category)
                VALUES ($1, $2, $3::vector, $4)
                """,
                chunk["section"],
                chunk["content"],
                vec_str,
                category,
            )
        total_inserted += len(chunks)
        print(f"  Inserted {len(chunks)} chunks from {filename}")

    total = await conn.fetchval("SELECT COUNT(*) FROM knowledge_base")
    print(f"\nDone. {total} total KB entries ({total_inserted} inserted this run).")
    await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
