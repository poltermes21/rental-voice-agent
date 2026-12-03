"""Run the retrieval evaluation and write data/eval/results.md."""
import json
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from rental_agent.embeddings import embed_texts
from rental_agent.evaluation import rank_metrics, tied_rank
from rental_agent.tools.find_listing import Filters, SearchRequest, rank_listings
from rental_agent.tools.listing_repository import PostgresListingRepository
from rental_agent.tools.search_agency_docs import PostgresDocsRepository

EVAL = Path(__file__).resolve().parent.parent / "data" / "eval"
LEADS = (0.03, 0.05, 0.10, 0.12)
DISTANCES = (0.65, 0.70, 0.75, 0.80)


def read_jsonl(name: str) -> list[dict]:
    return [json.loads(line) for line in (EVAL / name).read_text(encoding="utf-8").splitlines()]


def sentence(case: dict) -> str:
    """The same information as the structured request, as text, for the vector-only baseline."""
    features = ", ".join(f.removeprefix("has_").replace("_", " ") for f in case["features"])
    return (f"{case['bedrooms']}-bedroom flat in {case['zone']}, around {case['rent_around']} euros"
            f"{', with ' + features if features else ''}. {case['description']}")


class CachedCatalogue(PostgresListingRepository):
    _cache = None

    def catalogue(self):
        self._cache = self._cache or super().catalogue()
        return self._cache


def table(header: list[str], rows: list[list]) -> str:
    cells = [header, ["---"] * len(header)] + [
        [f"{v:.2f}" if isinstance(v, float) else str(v) for v in r] for r in rows]
    return "\n".join("| " + " | ".join(r) + " |" for r in cells)


def evaluate_identification(conn) -> str:
    cases = read_jsonl("identification.jsonl")
    texts = [c["description"] for c in cases] + [sentence(c) for c in cases]
    vectors = dict(zip(texts, embed_texts(texts)))
    repo = CachedCatalogue(conn)
    everything = Filters(False, None, None, None, [], None, [])

    ranks = {"vector only": [], "filters + features": [], "combined": []}
    combined = []  # (target, ranked rows)
    for case in cases:
        target = case["target"]
        rows = repo.search(everything, vectors[sentence(case)])
        ranks["vector only"].append(
            tied_rank({r["listing_id"]: -r["text_distance"] for r in rows}, target))
        fields = {k: case[k] for k in ("zone", "bedrooms", "rent_around", "features")}
        for name, description in (("filters + features", None), ("combined", case["description"])):
            ranked, _, _ = rank_listings(
                SearchRequest(**fields, description=description), repo, vectors.__getitem__)
            ranks[name].append(tied_rank({r["listing_id"]: r["score"] for r in ranked}, target))
        combined.append((target, ranked))

    metrics = {name: rank_metrics(values) for name, values in ranks.items()}
    columns = list(next(iter(metrics.values())))
    out = [f"## Listing identification ({len(cases)} cases)",
           table(["system", *columns], [[n, *m.values()] for n, m in metrics.items()]),
           f"Median candidates after filters: {sorted(len(r) for _, r in combined)[len(cases) // 2]}",
           "### Decision by minimum clear lead (combined)"]
    rows = []
    for lead in LEADS:
        right = wrong = ask_hit = 0
        for target, ranked in combined:
            if ranked and (len(ranked) == 1 or ranked[0]["score"] - ranked[1]["score"] >= lead):
                right += ranked[0]["listing_id"] == target
                wrong += ranked[0]["listing_id"] != target
            else:
                ask_hit += target in [r["listing_id"] for r in ranked[:3]]
        rows.append([lead, right, wrong, ask_hit, len(cases) - right - wrong - ask_hit])
    out.append(table(["lead", "identified right", "identified wrong", "asked, target in top 3",
                      "asked, target not in top 3"], rows))
    return "\n\n".join(out)


def evaluate_docs(conn) -> str:
    cases = read_jsonl("docs.jsonl")
    repo = PostgresDocsRepository(conn)
    results = [repo.nearest(v, 3) for v in embed_texts([c["question"] for c in cases])]
    answerable = [(c, r) for c, r in zip(cases, results) if c["gold"]]
    uncovered = [r for c, r in zip(cases, results) if not c["gold"]]
    rows = []
    for limit in DISTANCES:
        hits = {}
        for k in (1, 3):
            hits[k] = sum(
                any(f"{p['doc_name']}/{p['section']}" in c["gold"] and p["distance"] <= limit
                    for p in r[:k]) for c, r in answerable) / len(answerable)
        rejected = sum(r[0]["distance"] > limit for r in uncovered) / max(len(uncovered), 1)
        rows.append([limit, hits[1], hits[3], rejected])
    return "\n\n".join([
        f"## Agency documents ({len(answerable)} answerable, {len(uncovered)} not covered)",
        table(["max distance", "hit@1", "hit@3", "not covered rejected"], rows)])


def main() -> None:
    load_dotenv()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        report = "\n\n".join(["# Retrieval evaluation", evaluate_identification(conn),
                              evaluate_docs(conn)])
    (EVAL / "results.md").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
