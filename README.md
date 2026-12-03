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

## Data

`data/listings_final.csv` is **not** in the repo (git-ignored). It holds 1,974 semi-synthetic Barcelona listings; see `CLAUDE.md` for its provenance. Place it at that path before running the loading scripts.
