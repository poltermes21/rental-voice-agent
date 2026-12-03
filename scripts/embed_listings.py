"""Embed listing descriptions (only rows missing an embedding or embedded with another model)."""
import os

import psycopg
from dotenv import load_dotenv

from rental_agent.embeddings import MODEL, embed_texts, to_pgvector

load_dotenv()

BATCH = 100


def main() -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        todo = conn.execute(
            "select listing_id, description from listings "
            "where embedding is null or embedding_model is distinct from %s order by listing_id",
            (MODEL,),
        ).fetchall()
        for i in range(0, len(todo), BATCH):
            chunk = todo[i : i + BATCH]
            vectors = embed_texts([desc for _, desc in chunk])
            with conn.cursor() as cur:
                cur.executemany(
                    "update listings set embedding = %s::vector, embedding_model = %s "
                    "where listing_id = %s",
                    [(to_pgvector(v), MODEL, lid) for (lid, _), v in zip(chunk, vectors)],
                )
            conn.commit()
            print(f"embedded {min(i + BATCH, len(todo))}/{len(todo)}")
        total = conn.execute("select count(embedding) from listings").fetchone()[0]
    print(f"{total} listings have an embedding ({MODEL})")


if __name__ == "__main__":
    main()
