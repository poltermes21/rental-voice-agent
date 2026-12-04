"""Postgres access to the agency document chunks."""
import psycopg
from psycopg.rows import dict_row

from rental_agent.embeddings import to_pgvector


class PostgresDocsRepository:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def nearest(self, query_vector: list[float], limit: int) -> list[dict]:
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "select doc_name, section, content, embedding <=> %s::vector as distance "
                "from agency_doc_chunks order by distance limit %s",
                (to_pgvector(query_vector), limit),
            ).fetchall()
