"""Load data/listings_final.csv into the listings table (idempotent: upsert by listing_id)."""
import csv
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

load_dotenv()

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "listings_final.csv"

TEXT = ["listing_id", "source_asset_id", "status", "address", "street", "door", "postcode",
        "neighborhood", "district", "orientation", "condition", "furnished", "title",
        "description", "tone"]
INT = ["street_number", "floor", "monthly_rent_eur", "area_m2", "bedrooms", "bathrooms",
       "construction_year", "min_stay_months", "max_occupants", "deposit_months",
       "extra_guarantee_months"]
FLOAT = ["latitude", "longitude", "distance_to_metro_km", "distance_to_center_km",
         "min_income_ratio"]
BOOL = ["is_studio", "is_duplex", "is_top_floor", "exterior", "has_terrace", "has_lift",
        "has_air_conditioning", "has_parking", "has_storage_room", "has_built_in_wardrobes",
        "has_pool", "has_doorman", "has_garden", "pets_allowed", "smoking_allowed",
        "utilities_included"]
DATE = ["available_from"]
COLUMNS = TEXT + INT + FLOAT + BOOL + DATE + ["accepted_contract_types"]


def convert(row: dict) -> tuple:
    """Empty CSV cells become NULL: never invent a value."""
    out = {}
    for c in TEXT + DATE:
        out[c] = row[c] or None
    for c in INT:
        out[c] = int(float(row[c])) if row[c] else None
    for c in FLOAT:
        out[c] = float(row[c]) if row[c] else None
    for c in BOOL:
        out[c] = {"True": True, "False": False}[row[c]] if row[c] else None
    out["accepted_contract_types"] = row["accepted_contract_types"].split("|")
    return tuple(out[c] for c in COLUMNS)


def main() -> None:
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        rows = [convert(r) for r in csv.DictReader(f)]

    placeholders = ", ".join(["%s"] * len(COLUMNS))
    updates = ", ".join(f"{c} = excluded.{c}" for c in COLUMNS if c != "listing_id")
    sql = (f"insert into listings ({', '.join(COLUMNS)}) values ({placeholders}) "
           f"on conflict (listing_id) do update set {updates}")

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        with conn.cursor() as cur:
            cur.executemany(sql, rows)
        total = conn.execute("select count(*) from listings").fetchone()[0]
        by_status = conn.execute(
            "select status, count(*) from listings group by status order by status").fetchall()
    print(f"loaded {len(rows)} rows; table now has {total}")
    print(dict(by_status))


if __name__ == "__main__":
    main()
