import psycopg
from psycopg.rows import dict_row

PROFILE = ("move_in_date", "occupants", "has_pets", "contract_type", "monthly_income_eur")


class PostgresLeadRepository:
    """The caller commits."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self.conn = conn

    def find(self, phone: str) -> dict | None:
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "select lead_id::text, name from leads where phone = %s", (phone,)
            ).fetchone()

    def upsert(self, phone: str, name: str, email: str | None, profile: dict) -> str:
        columns = ("phone", "name", "email", *PROFILE)
        values = {"phone": phone, "name": name, "email": email, **profile}
        updates = ", ".join(f"{c} = coalesce(excluded.{c}, leads.{c})" for c in columns[1:])
        query = (
            f"insert into leads ({', '.join(columns)}, consent_at) "
            f"values ({', '.join(f'%({c})s' for c in columns)}, now()) "
            f"on conflict (phone) do update set {updates}, consent_at = now(), updated_at = now() "
            "returning lead_id::text"
        )
        return self.conn.execute(query, values).fetchone()[0]

    def upcoming_visits(self, lead_id: str) -> list[dict]:
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(
                "select v.visit_id::text, v.listing_id, l.address, lower(v.period) as starts_at "
                "from visits v join listings l using (listing_id) "
                "where v.lead_id = %s and v.status = 'confirmed' and upper(v.period) > now() "
                "order by 4",
                (lead_id,),
            ).fetchall()
