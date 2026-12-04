"""Run a whole booking against the database, then undo it."""
from datetime import date

import psycopg

from rental_agent.db import connect
from rental_agent.repositories.bookings import PostgresBookingRepository
from rental_agent.repositories.leads import PostgresLeadRepository
from rental_agent.repositories.listings import PostgresListingRepository
from rental_agent.tools.booking import AgencyCalendar
from rental_agent.tools.eligibility import LeadProfile

PHONE, NAME = "600000000", "Test Caller"


def main() -> None:
    checks: dict[str, bool] = {}
    with connect(autocommit=True) as conn, conn.transaction():
        calendar = AgencyCalendar(PostgresBookingRepository(conn), PostgresListingRepository(conn),
                                  PostgresLeadRepository(conn))
        listing_id = conn.execute(
            "select listing_id from listings where status = 'available' order by 1 limit 1"
        ).fetchone()[0]
        # a caller who meets any listing's conditions
        listing = PostgresListingRepository(conn).get_listing(listing_id)
        profile = LeadProfile(max(listing["available_from"], date.today()), 1, False,
                              listing["accepted_contract_types"][0], 100_000)

        slots = calendar.get_availability(listing_id).slots
        print("offered:", ", ".join(f"{s:%a %d %b %H:%M}" for s in slots))
        checks["three slots offered"] = len(slots) == 3

        held = calendar.hold_slot(listing_id, slots[0], profile)
        checks["slot held"] = held.status == "held"
        checks["same slot refused"] = (
            calendar.hold_slot(listing_id, slots[0], profile).status == "slot_taken"
        )
        confirmed = calendar.confirm_booking(held.visit_id, PHONE, NAME, profile, consent=True)
        checks["booking confirmed"] = confirmed.status == "confirmed"
        moved = calendar.reschedule(held.visit_id, slots[1], PHONE, NAME)
        checks["rescheduled"] = moved.status == "rescheduled"
        checks["cancelled"] = calendar.cancel(moved.visit_id, PHONE, NAME).status == "cancelled"
        raise psycopg.Rollback

    for label, ok in checks.items():
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
    raise SystemExit(0 if len(checks) == 6 and all(checks.values()) else 1)


if __name__ == "__main__":
    main()
