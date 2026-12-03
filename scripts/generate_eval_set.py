"""Generate the retrieval evaluation set into data/eval/ (seeded sampling, LLM phrasing)."""
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from openai import OpenAI
from psycopg.rows import dict_row

MODEL = "gpt-4.1-mini"
SEED = 42
N_LISTINGS = 100
N_UNCOVERED = 25
OUT = Path(__file__).resolve().parent.parent / "data" / "eval"
FEATURES = ["has_terrace", "has_lift", "has_parking", "has_air_conditioning", "has_pool",
            "has_garden", "has_storage_room", "furnished"]


def ask(client: OpenAI, prompt: str, temperature: float = 0.8) -> dict:
    response = client.chat.completions.create(
        model=MODEL, temperature=temperature, response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}])
    return json.loads(response.choices[0].message.content)


def identification_case(client: OpenAI, row: dict, rng: random.Random) -> dict:
    """Code picks the structured details (ground truth); the LLM only words a vague impression."""
    present = [f for f in FEATURES
               if (row[f] == "furnished" if f == "furnished" else row[f] is True)]
    request = {
        "zone": row["district"] if rng.random() < 0.4 else row["neighborhood"],
        "bedrooms": row["bedrooms"],
        "rent_around": int(round(row["monthly_rent_eur"] * rng.uniform(0.92, 1.08) / 50) * 50),
        "features": rng.sample(present, min(len(present), rng.randint(0, 2))),
    }
    prompt = (
        "A caller vaguely remembers a rental ad. Write one short spoken phrase (4 to 12 words) "
        "with the impression it left (style, light, layout, surroundings, condition). "
        "Paraphrase: never copy three consecutive words from the ad. Do not mention the "
        "neighbourhood, street, price, number of rooms, or these features: terrace, lift, "
        'parking, air conditioning, pool, garden, storage, furnished. Reply as JSON {"phrase": ...}.'
        f"\n\nAD:\n{row['title']}\n{row['description']}")
    return {"target": row["listing_id"], **request, "description": None, "_prompt": prompt}


def docs_cases(client: OpenAI, chunks: list[dict]) -> list[dict]:
    corpus = "\n\n".join(f"[{c['id']}] {c['content']}" for c in chunks)

    def question_for(chunk: dict) -> str:
        return ask(client, "Write one question a caller to a rental agency might ask on the phone "
                           "that this passage answers. Casual wording, avoid the passage's own terms "
                           f'where possible. JSON {{"question": ...}}.\n\n{chunk["content"]}')["question"]

    def gold_for(question: str) -> list[int]:
        return ask(client, "Which passages directly answer the question? Only passages that contain "
                           'the answer, not merely the same topic. JSON {"ids": [...]} (empty if none).'
                           f"\n\nQUESTION: {question}\n\nPASSAGES:\n{corpus}", temperature=0)["ids"]

    with ThreadPoolExecutor(8) as pool:
        questions = list(pool.map(question_for, chunks))
        titles = "; ".join(sorted({c["section"] for c in chunks}))
        questions += ask(client, f"Write {N_UNCOVERED} questions callers might ask a Barcelona rental "
                                 "agency whose answer is NOT in documents covering these topics: "
                                 f'{titles}. JSON {{"questions": [...]}}.')["questions"]
        gold = list(pool.map(gold_for, questions))
    by_id = {c["id"]: f"{c['doc_name']}/{c['section']}" for c in chunks}
    return [{"question": q, "gold": [by_id[i] for i in ids if i in by_id]}
            for q, ids in zip(questions, gold)]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def main() -> None:
    load_dotenv()
    client = OpenAI()
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as conn:
        listings = conn.execute("select * from listings order by listing_id").fetchall()
        chunks = conn.execute("select id, doc_name, section, content from agency_doc_chunks "
                              "order by doc_name, chunk_index").fetchall()

    cases = [identification_case(client, row, rng) for row in rng.sample(listings, N_LISTINGS)]
    with ThreadPoolExecutor(8) as pool:
        phrases = list(pool.map(lambda c: ask(client, c.pop("_prompt"))["phrase"], cases))
    for case, phrase in zip(cases, phrases):
        case["description"] = phrase
    write_jsonl(OUT / "identification.jsonl", cases)

    docs = docs_cases(client, chunks)
    write_jsonl(OUT / "docs.jsonl", docs)
    print(f"{len(cases)} identification cases, {len(docs)} docs questions "
          f"({sum(not d['gold'] for d in docs)} not covered) -> {OUT}")


if __name__ == "__main__":
    main()
