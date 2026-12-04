"""Check the leads schema and queries against the database. Rolls everything back."""
from datetime import date

from rental_agent.db import connect
from rental_agent.repositories.leads import PostgresLeadRepository
from rental_agent.tools.eligibility import LeadProfile
from rental_agent.tools.leads import my_visits, save_lead


def main() -> None:
    with connect() as conn:
        repo = PostgresLeadRepository(conn)
        profile = LeadProfile(date(2030, 1, 15), 2, False, "permanent", 3200)
        first = save_lead(repo, "600 000 000", "Test Caller", profile, consent=True)
        again = save_lead(repo, "600000000", "Test", LeadProfile(occupants=3), consent=True)
        conn.execute(
            "insert into visits (listing_id, agent_id, period, status, lead_id) "
            "select listing_id, (select min(agent_id) from sales_agents), "
            "tstzrange('2030-01-07 10:00+01', '2030-01-07 10:30+01'), 'confirmed', %s "
            "from listings limit 1",
            (first.lead_id,),
        )
        found = my_visits(repo, "600000000", "Test")
        income = conn.execute("select monthly_income_eur from leads where lead_id = %s",
                              (first.lead_id,)).fetchone()[0]
        checks = {
            "lead saved": first.status == "saved",
            "same phone updates the same lead": again.lead_id == first.lead_id,
            "unanswered fields are kept": income == 3200,
            "visits found with phone and name": bool(found) and len(found["visits"]) == 1,
            "other name sees nothing": my_visits(repo, "600000000", "Someone") is None,
        }
        conn.rollback()
    for label, ok in checks.items():
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
    raise SystemExit(0 if all(checks.values()) else 1)


if __name__ == "__main__":
    main()
