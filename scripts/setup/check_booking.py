"""Check the booking schema: test data and no double booking. Rolls everything back."""
import psycopg

from rental_agent.db import connect

INSERT = (
    "insert into visits (listing_id, agent_id, period, status, hold_expires_at) "
    "values (%s, %s, tstzrange(%s, %s), %s, now() + interval '5 minutes')"
)


def main() -> None:
    failed = 0
    with connect() as conn:
        listings = [r[0] for r in conn.execute("select listing_id from listings limit 2")]
        agents = [r[0] for r in conn.execute("select agent_id from sales_agents order by 1")]
        shifts = conn.execute("select count(*) from agent_shifts").fetchone()[0]
        print(f"agents: {len(agents)}, shifts: {shifts}")

        def attempt(label, listing, agent, start, end, status, allowed):
            nonlocal failed
            try:
                with conn.transaction():
                    conn.execute(INSERT, (listings[listing], agents[agent],
                                          f"2030-01-07 {start}+01", f"2030-01-07 {end}+01", status))
                result = True
            except psycopg.errors.ExclusionViolation:
                result = False
            failed += result is not allowed
            print(f"{'ok  ' if result is allowed else 'FAIL'} {label}: "
                  f"{'accepted' if result else 'rejected'}")

        attempt("first hold", 0, 0, "10:00", "10:30", "held", True)
        attempt("same agent, overlapping", 1, 0, "10:15", "10:45", "confirmed", False)
        attempt("same listing, other agent", 0, 1, "10:00", "10:30", "held", False)
        attempt("same agent, right after", 1, 0, "10:30", "11:00", "confirmed", True)
        attempt("cancelled visit does not block", 0, 0, "10:00", "10:30", "cancelled", True)
        conn.rollback()
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
