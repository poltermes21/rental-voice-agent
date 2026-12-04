from datetime import datetime, time

import psycopg
from psycopg.rows import dict_row

from rental_agent.tools.booking import Settings

_OVERLAP = "period && tstzrange(%s, %s)"
_CONFLICTS = (psycopg.errors.ExclusionViolation, psycopg.errors.DeadlockDetected)


class PostgresBookingRepository:
    """Use an autocommit connection, so each transaction() is visible to other calls at once."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self.conn = conn

    def transaction(self):
        return self.conn.transaction()

    def settings(self) -> Settings:
        return Settings(*self.conn.execute(
            "select timezone, visit_minutes, min_lead_minutes, hold_minutes "
            "from agencies order by agency_id limit 1"
        ).fetchone())

    def shifts(self) -> list[tuple[int, int, time, time]]:
        return self.conn.execute(
            "select agent_id, weekday, start_time, end_time from agent_shifts "
            "join sales_agents using (agent_id) where active"
        ).fetchall()

    def time_off(self, start: datetime, end: datetime) -> list[tuple[int, datetime, datetime]]:
        return self.conn.execute(
            f"select agent_id, lower(period), upper(period) from time_off where {_OVERLAP}",
            (start, end),
        ).fetchall()

    def busy(self, start: datetime, end: datetime) -> list[tuple[int, str, datetime, datetime]]:
        return self.conn.execute(
            "select agent_id, listing_id, lower(period), upper(period) from visits "
            "where (status = 'confirmed' or (status = 'held' and hold_expires_at > now())) "
            f"and {_OVERLAP}",
            (start, end),
        ).fetchall()

    def expire_holds(self) -> None:
        self.conn.execute(
            "update visits set status = 'expired' "
            "where status = 'held' and hold_expires_at <= now()"
        )

    def _insert(self, query: str, params: tuple) -> str | None:
        try:
            with self.conn.transaction():  # savepoint: a conflict does not abort the outer one
                row = self.conn.execute(query, params).fetchone()
                return row[0] if row else None
        except _CONFLICTS:
            return None

    def insert_hold(self, listing_id: str, agent_id: int, start: datetime, end: datetime,
                    minutes: int) -> str | None:
        return self._insert(
            "insert into visits (listing_id, agent_id, period, status, hold_expires_at) "
            "values (%s, %s, tstzrange(%s, %s), 'held', now() + make_interval(mins => %s)) "
            "returning visit_id::text",
            (listing_id, agent_id, start, end, minutes),
        )

    def insert_confirmed(self, listing_id: str, agent_id: int, start: datetime, end: datetime,
                         lead_id: str) -> str | None:
        return self._insert(
            "insert into visits (listing_id, agent_id, period, status, lead_id) "
            "values (%s, %s, tstzrange(%s, %s), 'confirmed', %s) returning visit_id::text",
            (listing_id, agent_id, start, end, lead_id),
        )

    def get_visit(self, visit_id: str) -> dict | None:
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "select listing_id, agent_id, status, lower(period) as starts_at, "
                "upper(period) as ends_at, lead_id::text from visits where visit_id = %s",
                (visit_id,),
            ).fetchone()

    def confirm(self, visit_id: str, lead_id: str) -> bool:
        return self._insert(
            "update visits set status = 'confirmed', lead_id = %s, hold_expires_at = null "
            "where visit_id = %s and status in ('held', 'expired') returning visit_id::text",
            (lead_id, visit_id),
        ) is not None

    def set_status(self, visit_id: str, status: str) -> None:
        self.conn.execute("update visits set status = %s where visit_id = %s", (status, visit_id))
