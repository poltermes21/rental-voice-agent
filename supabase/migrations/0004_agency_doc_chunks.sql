create table public.agency_doc_chunks (
    id               bigint generated always as identity primary key,
    doc_name         text not null,
    doc_title        text not null,
    section          text not null,
    chunk_index      integer not null,
    content          text not null,
    embedding        vector(1536) not null,
    embedding_model  text not null,
    doc_hash         text not null,
    unique (doc_name, chunk_index)
);

create index agency_doc_chunks_embedding_idx on public.agency_doc_chunks
    using hnsw (embedding vector_cosine_ops);

alter table public.agency_doc_chunks enable row level security;
