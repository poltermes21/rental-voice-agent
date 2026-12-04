"""Try find_listing by hand, e.g.:
python scripts/try/find_listing.py --zone gracia --bedrooms 2 --rent 1400 --feature has_terrace
"""
import argparse

from rental_agent.db import connect
from rental_agent.embeddings import embed_text
from rental_agent.repositories.listings import PostgresListingRepository
from rental_agent.tools.find_listing import FEATURES, SearchRequest, find_listing


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--mode", default="identify", choices=["identify", "search"])
    p.add_argument("--zone")
    p.add_argument("--zone-strict", action="store_true")
    p.add_argument("--bedrooms", type=int)
    p.add_argument("--rent", type=int, dest="rent_around")
    p.add_argument("--feature", action="append", default=[], choices=sorted(FEATURES), dest="features")
    p.add_argument("--require", action="append", default=[], choices=sorted(FEATURES), dest="required_features")
    p.add_argument("--description")
    p.add_argument("--street")
    p.add_argument("--floor", type=int)
    p.add_argument("--area", type=int, dest="area_m2")
    p.add_argument("--bathrooms", type=int)
    p.add_argument("--near-metro", action="store_true")
    p.add_argument("--near-center", action="store_true")
    p.add_argument("--new-building", action="store_true")
    request = SearchRequest(**vars(p.parse_args()))

    with connect() as conn:
        result = find_listing(request, PostgresListingRepository(conn), embed_text)

    print(f"status={result.status} total={result.total} relaxed={result.relaxed} "
          f"unknown_zone={result.unknown_zone} differs={result.differs} "
          f"zone_to_confirm={result.zone_to_confirm}")
    for c in result.candidates:
        print(f"{c['score']:.3f}  {c['listing_id']}  {c['monthly_rent_eur']}€  {c['bedrooms']}bd  "
              f"{c['neighborhood']}  [{c['status']}]  {c['street']}")


if __name__ == "__main__":
    main()
