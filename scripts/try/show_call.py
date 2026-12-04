"""Print the event log of a call (the latest one by default).

python scripts/try/show_call.py [call_id]
"""
import sys

from rental_agent.db import connect


def main() -> None:
    with connect() as conn:
        call_id = sys.argv[1] if len(sys.argv) > 1 else None
        if not call_id:
            row = conn.execute(
                "select call_id::text from call_events order by event_id desc limit 1").fetchone()
            if not row:
                raise SystemExit("no calls logged yet")
            call_id = row[0]
        rows = conn.execute(
            "select seq, created_at, kind, task_id::text, payload from call_events "
            "where call_id = %s order by seq", (call_id,)).fetchall()
    print(f"call {call_id}")
    for seq, at, kind, task_id, payload in rows:
        print(f"{seq:3} {at:%H:%M:%S.%f} {kind:15} {(task_id or '')[:8]:8} {payload or ''}")


if __name__ == "__main__":
    main()
