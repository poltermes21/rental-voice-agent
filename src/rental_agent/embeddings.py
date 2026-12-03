from openai import OpenAI

MODEL = "text-embedding-3-small"
DIM = 1536

_client: OpenAI | None = None


def embed_texts(texts: list[str]) -> list[list[float]]:
    global _client
    if _client is None:
        _client = OpenAI()
    resp = _client.embeddings.create(model=MODEL, input=texts)
    return [d.embedding for d in resp.data]


def to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(map(repr, vec)) + "]"
