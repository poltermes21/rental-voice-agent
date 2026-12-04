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
python scripts/setup/check_db.py
```

## Load the data

From an empty database, after applying the migrations. Needs `OPENAI_API_KEY` in `.env`.

```bash
python scripts/setup/load_listings.py       # data/listings_final.csv -> listings
python scripts/setup/embed_listings.py      # embeds descriptions (OpenAI, a few cents at most)
python scripts/setup/make_agency_pdfs.py    # data/agency_docs/*.md -> PDFs (test documents)
python scripts/setup/ingest_agency_docs.py  # syncs data/agency_docs/*.pdf with the database
```

With your own agency documents, put the PDFs in `data/agency_docs/` and skip `make_agency_pdfs.py`.

## Find a listing

```bash
python scripts/try/find_listing.py --zone gracia --bedrooms 2 --rent 1400 --feature has_terrace
```

## Voice latency spike

Throwaway prototype (not kept in the repo): Pipecat, local WebRTC, Deepgram Nova-3 STT, `gpt-4.1-mini`, Deepgram Aura-2 TTS. No tools or data, one speaker, measured locally (a real network or phone line adds delay).

| Spanish, dynamic keyterms (17 turns) | Median | p95 |
| --- | --- | --- |
| End-of-speech wait | 0.20 s | 0.20 s |
| Transcription | 0.14 s | 0.23 s |
| LLM | 0.60 s | 0.95 s |
| First sentence | 0.24 s | 0.55 s |
| Speech synthesis | 0.23 s | 0.23 s |
| **Total** | **1.62 s** | **2.07 s** |

**Place names** (Barcelona neighbourhoods and streets) are the weak point of the STT:
- Without keyterms, English recognised 1 of 21 names and Spanish 6; with neighbourhood keyterms, 10 and 13 (recorded audio, 15 phrases).
- Boosting the streets of the mentioned zone, as bare names ("Verdi", not "Carrer de Verdi"), got 5 of 5 recorded streets in Spanish. Live streaming did worse than recordings, so these figures are optimistic.
- The names always boosted were picked from this speaker's failures. The agent must still match by resemblance and confirm.

## Retrieval evaluation

These figures were measured with the English documents and queries; they are to be redone in Spanish.

```bash
python scripts/eval/generate_eval_set.py     # only to rebuild the cases (LLM calls)
python scripts/eval/run_retrieval_eval.py    # writes data/eval/results.md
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

`data/` is **not** in the repo (git-ignored): neither the listings CSV nor the agency documents.

`data/listings_final.csv` holds 1,974 semi-synthetic Barcelona listings; see `CLAUDE.md` for its provenance. Place it at that path before running the setup scripts.
