"""Check the DB connection and that pgvector and PostGIS are enabled."""
from rental_agent.db import connect


def main() -> None:
    with connect() as conn:
        rows = conn.execute(
            "select extname, extversion from pg_extension "
            "where extname in ('vector', 'postgis') order by extname"
        ).fetchall()
    found = dict(rows)
    for name in ("vector", "postgis"):
        print(f"{name}: {found.get(name, 'MISSING')}")
    raise SystemExit(0 if len(found) == 2 else 1)


if __name__ == "__main__":
    main()
