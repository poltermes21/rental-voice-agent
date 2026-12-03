"""Sync data/agency_docs/*.pdf with the agency_doc_chunks table."""
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from rental_agent.chunking import Chunk, chunk_document
from rental_agent.doc_sync import content_hash, plan_sync
from rental_agent.embeddings import MODEL, embed_texts, to_pgvector
from rental_agent.pdf_loader import load_pdf

load_dotenv()

DOCS_DIR = Path(__file__).resolve().parent.parent / "data" / "agency_docs"


def read_documents(paths: list[Path]):
    docs: dict[str, tuple[str, list[Chunk]]] = {}
    hashes: dict[str, str | None] = {}
    errors: dict[str, str] = {}
    for path in paths:
        try:
            parsed = load_pdf(path)
            chunks = chunk_document(parsed.title, parsed.sections)
            if not chunks:
                raise ValueError("no chunks produced")
        except Exception as exc:  # one bad PDF must not block the others
            hashes[path.stem], errors[path.stem] = None, str(exc)
            continue
        docs[path.stem] = (parsed.title, chunks)
        hashes[path.stem] = content_hash(MODEL, [c.content for c in chunks])
    return docs, hashes, errors


def main() -> None:
    paths = sorted(DOCS_DIR.glob("*.pdf"))
    if not paths:  # guard: an empty folder must not wipe the table
        raise SystemExit(f"no PDFs found in {DOCS_DIR}")
    docs, hashes, errors = read_documents(paths)

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        stored = dict(conn.execute("select distinct doc_name, doc_hash from agency_doc_chunks"))
        plan = plan_sync(hashes, stored)

        rows = [
            (name, docs[name][0], chunk.section or "", i, chunk.content, hashes[name])
            for name in plan.added + plan.updated
            for i, chunk in enumerate(docs[name][1])
        ]
        vectors = embed_texts([r[4] for r in rows]) if rows else []

        with conn.cursor() as cur:
            stale = plan.updated + plan.removed
            if stale:
                cur.execute("delete from agency_doc_chunks where doc_name = any(%s)", (stale,))
            if rows:
                cur.executemany(
                    "insert into agency_doc_chunks (doc_name, doc_title, section, chunk_index, "
                    "content, doc_hash, embedding, embedding_model) "
                    "values (%s, %s, %s, %s, %s, %s, %s::vector, %s)",
                    [(*r, to_pgvector(v), MODEL) for r, v in zip(rows, vectors)],
                )
        total = conn.execute("select count(*) from agency_doc_chunks").fetchone()[0]

    for label in ("added", "updated", "unchanged", "removed"):
        if names := getattr(plan, label):
            print(f"{label}: {', '.join(names)}")
    for name in plan.failed:
        print(f"failed: {name} ({errors[name]})")
    print(f"{total} chunks in the table")
    if plan.failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
