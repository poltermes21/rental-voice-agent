"""Try the docs search: python scripts/search_agency_docs.py "who pays the agency fees?"."""
import os
import sys

import psycopg
from dotenv import load_dotenv

from rental_agent.embeddings import embed_texts, to_pgvector

load_dotenv()

query = " ".join(sys.argv[1:]) or "who pays the agency fees?"
vec = to_pgvector(embed_texts([query])[0])

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    rows = conn.execute(
        "select doc_name, section, embedding <=> %s::vector as dist from agency_doc_chunks "
        "order by dist limit 3",
        (vec,),
    ).fetchall()

print(f"query: {query}")
for doc, section, dist in rows:
    print(f"{dist:.3f}  {doc}  /  {section}")
