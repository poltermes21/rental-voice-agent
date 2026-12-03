alter table public.listings
    add column embedding vector(1536),
    add column embedding_model text;

create index listings_embedding_idx on public.listings
    using hnsw (embedding vector_cosine_ops);
