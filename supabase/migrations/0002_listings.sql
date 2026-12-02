-- Nullable columns mean "not stated in the ad".
create table public.listings (
    listing_id                text primary key,
    source_asset_id           text not null,
    status                    text not null check (status in ('available', 'reserved', 'rented')),

    address                   text not null unique,
    street                    text not null,
    street_number             integer,
    floor                     integer,
    door                      text,
    postcode                  text not null check (postcode ~ '^[0-9]{5}$'),
    neighborhood              text not null,
    district                  text not null,
    latitude                  double precision not null,
    longitude                 double precision not null,
    geog                      geography(point, 4326)
        generated always as (st_setsrid(st_makepoint(longitude, latitude), 4326)::geography) stored,
    distance_to_metro_km      numeric(5, 2),
    distance_to_center_km     numeric(5, 2),

    monthly_rent_eur          integer not null check (monthly_rent_eur > 0),
    area_m2                   integer not null check (area_m2 > 0),
    bedrooms                  integer not null check (bedrooms >= 0),
    bathrooms                 integer not null check (bathrooms >= 0),
    is_studio                 boolean not null,
    is_duplex                 boolean not null,
    is_top_floor              boolean not null,
    exterior                  boolean,
    orientation               text,
    construction_year         integer,
    condition                 text not null
        check (condition in ('good_condition', 'needs_renovation', 'new_build', 'refurbished')),
    has_terrace               boolean not null,
    has_lift                  boolean not null,
    has_air_conditioning      boolean not null,
    has_parking               boolean not null,
    has_storage_room          boolean not null,
    has_built_in_wardrobes    boolean not null,
    has_pool                  boolean not null,
    has_doorman               boolean not null,
    has_garden                boolean not null,

    furnished                 text not null check (furnished in ('furnished', 'kitchen_only', 'unfurnished')),
    pets_allowed              boolean,
    smoking_allowed           boolean,
    available_from            date not null,
    min_stay_months           integer,
    max_occupants             integer,
    min_income_ratio          numeric(3, 1),
    accepted_contract_types   text[] not null,
    deposit_months            integer not null,
    extra_guarantee_months    integer not null check (extra_guarantee_months between 0 and 2),
    utilities_included        boolean not null,

    title                     text not null,
    description               text not null,
    tone                      text not null check (tone in ('agency', 'brief', 'detailed', 'owner'))
);

create index listings_status_idx on public.listings (status);
create index listings_neighborhood_idx on public.listings (neighborhood);
create index listings_rent_idx on public.listings (monthly_rent_eur);
create index listings_geog_idx on public.listings using gist (geog);

-- No policies: the public API gets no access; the backend bypasses RLS.
alter table public.listings enable row level security;
