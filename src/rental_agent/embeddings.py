from openai import OpenAI

from rental_agent.config import load_env

MODEL = "text-embedding-3-small"
DIM = 1536

_client: OpenAI | None = None


def embed_texts(texts: list[str]) -> list[list[float]]:
    global _client
    if _client is None:
        load_env()
        _client = OpenAI()
    resp = _client.embeddings.create(model=MODEL, input=texts)
    return [d.embedding for d in resp.data]


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]


def to_pgvector(vec: list[float]) -> str:
    return "[" + ",".join(map(repr, vec)) + "]"
