"""Passages from the agency documents that may answer a question."""
from collections.abc import Callable
from typing import Protocol

LIMIT = 3
# Cosine distance above which a passage is unrelated. It does not filter on-topic questions
# the documents do not cover: whoever reads the passages must check they answer the question.
MAX_DISTANCE = 0.70


class DocsRepository(Protocol):
    def nearest(self, query_vector: list[float], limit: int) -> list[dict]:
        """Closest chunks with doc_name, section, content and distance."""


def search_agency_docs(
    question: str,
    repo: DocsRepository,
    embed: Callable[[str], list[float]],
    limit: int = LIMIT,
) -> list[dict]:
    """Relevant passages, closest first. [] means the documents do not cover it."""
    if not question.strip():
        return []
    return [p for p in repo.nearest(embed(question), limit) if p["distance"] <= MAX_DISTANCE]
