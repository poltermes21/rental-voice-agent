"""Postgres implementation of the listing search."""
import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from rental_agent.embeddings import to_pgvector
from rental_agent.tools.find_alternatives import AlternativeFilters
from rental_agent.tools.find_listing import BOOLEAN_FEATURES, Filters

_COLUMNS = (
    "listing_id, status, address, street, floor, neighborhood, district, monthly_rent_eur, "
    "area_m2, bedrooms, bathrooms, title, furnished, condition, construction_year, "
    "distance_to_metro_km, distance_to_center_km, available_from, max_occupants, pets_allowed, "
    "accepted_contract_types, min_income_ratio, " + ", ".join(sorted(BOOLEAN_FEATURES))
)

_DETAILS = _COLUMNS + (
    ", street_number, postcode, orientation, has_built_in_wardrobes, has_doorman, "
    "smoking_allowed, min_stay_months, deposit_months, extra_guarantee_months, "
    "utilities_included, description"
)


class PostgresListingRepository:
    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def catalogue(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for district, hood in self.conn.execute(
            "select distinct district, neighborhood from listings order by 1, 2"
        ):
            result.setdefault(district, []).append(hood)
        return result

    def search(self, filters: Filters, query_vector: list[float] | None) -> list[dict]:
        params: dict = {"hoods": filters.neighbourhoods}
        where = [sql.SQL("true")]
        if filters.only_available:
            where.append(sql.SQL("status = 'available'"))
        for clause, name, value in (
            ("bedrooms = %(bedrooms)s", "bedrooms", filters.bedrooms),
            ("monthly_rent_eur >= %(rent_min)s", "rent_min", filters.rent_min),
            ("monthly_rent_eur <= %(rent_max)s", "rent_max", filters.rent_max),
        ):
            if value is not None:
                where.append(sql.SQL(clause))
                params[name] = value
        for feature in filters.required_features:
            if feature == "furnished":
                where.append(sql.SQL("furnished = 'furnished'"))
            else:
                where.append(sql.SQL("{} is true").format(sql.Identifier(feature)))

        zone_meters = "null::double precision"
        if filters.neighbourhoods:
            zone_meters = "st_distance(l.geog, zone.center)"
            in_zone = "neighborhood = any(%(hoods)s)"
            if filters.nearby_meters:
                in_zone = f"({in_zone} or st_dwithin(l.geog, zone.center, %(nearby)s))"
                params["nearby"] = filters.nearby_meters
            where.append(sql.SQL(in_zone))

        text_distance = "null::double precision"
        if query_vector is not None:
            text_distance = "l.embedding <=> %(vector)s::vector"
            params["vector"] = to_pgvector(query_vector)

        query = sql.SQL(
            "with zone as (select st_centroid(st_collect(geog::geometry))::geography as center "
            "from listings where neighborhood = any(%(hoods)s)) "
            "select {columns}, {text} as text_distance, {meters} as zone_meters "
            "from listings l cross join zone where {where}"
        ).format(
            columns=sql.SQL(_COLUMNS),
            text=sql.SQL(text_distance),
            meters=sql.SQL(zone_meters),
            where=sql.SQL(" and ").join(where),
        )
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(query, params).fetchall()

    def get_listing(self, listing_id: str) -> dict | None:
        query = sql.SQL("select {} from listings where listing_id = %s").format(sql.SQL(_COLUMNS))
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(query, (listing_id,)).fetchone()

    def get_details(self, listing_id: str) -> dict | None:
        """Everything that can be told to a caller about one listing."""
        query = sql.SQL("select {} from listings where listing_id = %s").format(sql.SQL(_DETAILS))
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(query, (listing_id,)).fetchone()

    def similar(self, original_id: str, filters: AlternativeFilters) -> list[dict]:
        params = {
            "id": original_id, "bedrooms": filters.bedrooms, "rent_min": filters.rent_min,
            "rent_max": filters.rent_max, "hoods": filters.neighbourhoods,
        }
        places = ["l.neighborhood = any(%(hoods)s)"]
        if filters.nearby_meters:
            places.append("st_dwithin(l.geog, o.geog, %(nearby)s)")
            params["nearby"] = filters.nearby_meters
        if filters.district:
            places.append("l.district = %(district)s")
            params["district"] = filters.district
        columns = ", ".join(f"l.{c.strip()}" for c in _COLUMNS.split(","))
        query = sql.SQL(
            "with o as (select geog, embedding from listings where listing_id = %(id)s) "
            "select {columns}, st_distance(l.geog, o.geog) as meters, "
            "l.embedding <=> o.embedding as text_distance "
            "from listings l cross join o "
            "where l.status = 'available' and l.listing_id <> %(id)s "
            "and l.bedrooms = %(bedrooms)s "
            "and l.monthly_rent_eur between %(rent_min)s and %(rent_max)s and ({places})"
        ).format(columns=sql.SQL(columns), places=sql.SQL(" or ".join(places)))
        with self.conn.cursor(row_factory=dict_row) as cur:
            return cur.execute(query, params).fetchall()
