# bcn-rental-voice-agent

Voice intake agent for a Barcelona rental agency. See `CLAUDE.md` for the architecture and `ROADMAP.md` for progress.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -e ".[dev]"
cp .env.example .env            # then fill in the values
```

## Database

Schema lives in `supabase/migrations/`. Apply the files in order (SQL editor in the Supabase dashboard, or `supabase db push`). Check it with:

```bash
python scripts/check_db.py
```

## Data

`data/listings_final.csv` is **not** in the repo (git-ignored). It holds 1,974 semi-synthetic Barcelona listings; see `CLAUDE.md` for its provenance. Place it at that path before running the loading scripts.
