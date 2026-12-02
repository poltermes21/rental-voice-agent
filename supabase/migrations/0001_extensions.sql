-- Extensions needed by the project.
create extension if not exists vector;   -- pgvector: embeddings and similarity search
create extension if not exists postgis;  -- geo distance for alternatives
