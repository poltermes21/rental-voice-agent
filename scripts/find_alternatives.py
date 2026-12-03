"""Try find_alternatives by hand, e.g.:
python scripts/find_alternatives.py BCN-0001 --pets --income 3000
"""
import argparse
import os
from datetime import date

import psycopg
from dotenv import load_dotenv

from rental_agent.tools.eligibility import LeadProfile
from rental_agent.tools.find_alternatives import find_alternatives
from rental_agent.tools.listing_repository import PostgresListingRepository


def main() -> None:
    load_dotenv()
    p = argparse.ArgumentParser()
    p.add_argument("listing_id")
    p.add_argument("--zone")
    p.add_argument("--no-text", action="store_true", help="rank without description similarity")
    p.add_argument("--move-in", type=date.fromisoformat)
    p.add_argument("--occupants", type=int)
    p.add_argument("--pets", action=argparse.BooleanOptionalAction)
    p.add_argument("--contract")
    p.add_argument("--income", type=float)
    a = p.parse_args()
    profile = LeadProfile(a.move_in, a.occupants, a.pets, a.contract, a.income)

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        result = find_alternatives(a.listing_id, PostgresListingRepository(conn), profile,
                                   zone=a.zone, use_text=not a.no_text)

    o = result.original
    print(f"original: {o['listing_id']}  {o['monthly_rent_eur']}€  {o['bedrooms']}bd  "
          f"{o['area_m2']}m2  {o['neighborhood']}  [{o['status']}]")
    print(f"widened={result.widened} unknown_zone={result.unknown_zone}")
    for alt in result.alternatives:
        row, e = alt.listing, alt.eligibility
        print(f"{alt.score:.3f}  {row['listing_id']}  {row['monthly_rent_eur']}€  {row['area_m2']}m2  "
              f"{row['neighborhood']}  {row['meters']:.0f}m  {e.status} {e.reasons}")


if __name__ == "__main__":
    main()
