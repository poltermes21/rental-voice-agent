"""Try the docs search: python scripts/try/search_agency_docs.py "who pays the agency fees?"."""
import sys

from rental_agent.db import connect
from rental_agent.embeddings import embed_text
from rental_agent.repositories.docs import PostgresDocsRepository
from rental_agent.tools.search_agency_docs import search_agency_docs


def main() -> None:
    query = " ".join(sys.argv[1:]) or "who pays the agency fees?"
    with connect() as conn:
        passages = search_agency_docs(query, PostgresDocsRepository(conn), embed_text)
    print(f"query: {query}")
    if not passages:
        print("nothing in the documents covers this")
    for p in passages:
        print(f"{p['distance']:.3f}  {p['doc_name']}  /  {p['section']}")


if __name__ == "__main__":
    main()
