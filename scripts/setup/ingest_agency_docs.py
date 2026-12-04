"""Sync data/agency_docs/*.pdf with the agency_doc_chunks table."""
from pathlib import Path

from rental_agent.config import AGENCY_DOCS_DIR
from rental_agent.db import connect
from rental_agent.embeddings import MODEL, embed_texts, to_pgvector
from rental_agent.ingestion.chunking import Chunk, chunk_document
from rental_agent.ingestion.doc_sync import content_hash, plan_sync
from rental_agent.ingestion.pdf_loader import load_pdf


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
    paths = sorted(AGENCY_DOCS_DIR.glob("*.pdf"))
    if not paths:  # guard: an empty folder must not wipe the table
        raise SystemExit(f"no PDFs found in {AGENCY_DOCS_DIR}")
    docs, hashes, errors = read_documents(paths)

    with connect() as conn:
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
