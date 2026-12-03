"""Try the docs search: python scripts/search_agency_docs.py "who pays the agency fees?"."""
import os
import sys

import psycopg
from dotenv import load_dotenv

from rental_agent.embeddings import embed_texts
from rental_agent.tools.search_agency_docs import PostgresDocsRepository, search_agency_docs

load_dotenv()

query = " ".join(sys.argv[1:]) or "who pays the agency fees?"

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    passages = search_agency_docs(query, PostgresDocsRepository(conn), lambda t: embed_texts([t])[0])

print(f"query: {query}")
if not passages:
    print("nothing in the documents covers this")
for p in passages:
    print(f"{p['distance']:.3f}  {p['doc_name']}  /  {p['section']}")
