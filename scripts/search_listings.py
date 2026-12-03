"""Try the vector search: python scripts/search_listings.py "bright flat with a terrace in Gracia"."""
import os
import sys

import psycopg
from dotenv import load_dotenv

from rental_agent.embeddings import embed_texts, to_pgvector

load_dotenv()

query = " ".join(sys.argv[1:]) or "bright 2-bedroom flat with a terrace in Gracia"
vec = to_pgvector(embed_texts([query])[0])

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    rows = conn.execute(
        "select listing_id, title, neighborhood, monthly_rent_eur, status, "
        "embedding <=> %s::vector as dist from listings "
        "where embedding is not null order by dist limit 5",
        (vec,),
    ).fetchall()

print(f"query: {query}")
for lid, title, hood, rent, status, dist in rows:
    print(f"{dist:.3f}  {lid}  {rent}€  {hood}  [{status}]  {title}")
