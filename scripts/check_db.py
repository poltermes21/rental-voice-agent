"""Check the DB connection and that pgvector and PostGIS are enabled."""
import os

import psycopg
from dotenv import load_dotenv

load_dotenv()

with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
    rows = conn.execute(
        "select extname, extversion from pg_extension "
        "where extname in ('vector', 'postgis') order by extname"
    ).fetchall()

found = dict(rows)
for name in ("vector", "postgis"):
    print(f"{name}: {found.get(name, 'MISSING')}")
raise SystemExit(0 if len(found) == 2 else 1)
