# bcn-rental-voice-agent

Voice intake agent for a Barcelona rental agency. See `CLAUDE.md` for the architecture and `ROADMAP.md` for progress.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -e .
cp .env.example .env            # then fill in the values
```

## Database

Schema lives in `supabase/migrations/`. Apply the files in order by pasting each one in the Supabase dashboard SQL editor (never edit a file already applied: add a new one). Python connects straight to Postgres with `DATABASE_URL`. Check it with:

```bash
python scripts/check_db.py
```

## Find a listing

```bash
python scripts/find_listing.py --zone gracia --bedrooms 2 --rent 1400 --feature has_terrace
```

## Retrieval evaluation

```bash
python scripts/generate_eval_set.py     # only to rebuild the cases (LLM calls)
python scripts/run_retrieval_eval.py    # writes data/eval/results.md
```

**Listing identification** (100 cases, median 8 candidates after filters):

| System | recall@1 | recall@3 | recall@5 | MRR |
| --- | --- | --- | --- | --- |
| Vector similarity only | 0.05 | 0.11 | 0.22 | 0.13 |
| SQL filters + features | 0.45 | 0.73 | 0.83 | 0.63 |
| Filters + features + description similarity | 0.47 | 0.67 | 0.78 | 0.61 |

Filtering first matters far more than similarity. The description similarity shows no clear gain (differences are within noise at this size); it is kept to be re-measured with more realistic queries.

A listing is declared identified only if it is the single match or leads the second by 0.12: 20 of 100 cases, none wrong. At a 0.03 lead it was 49 cases with 14 wrong. In the rest the agent asks.

**Agency documents** (47 answerable and 22 uncovered questions), maximum cosine distance 0.70: the answer is in the top 3 for 96% of answerable questions, and 27% of uncovered ones are rejected. The two distance distributions overlap, so the cutoff only removes unrelated questions; the LLM still has to check that a passage answers.

**Limitations**
- Queries are synthetic and their details come from the target listing: no misremembered facts or transcription errors, so results are optimistic.
- The same LLM wrote the document questions and labelled the correct passages, with no human review.
- Thresholds were chosen on the same cases that report them. Choosing the identification threshold on one random half (values 0.08 to 0.11) gave 0 to 3 wrong identifications on the other half.
- Alternatives are not evaluated yet (no ground truth defined).

## Data

`data/listings_final.csv` is **not** in the repo (git-ignored). It holds 1,974 semi-synthetic Barcelona listings; see `CLAUDE.md` for its provenance. Place it at that path before running the loading scripts.
