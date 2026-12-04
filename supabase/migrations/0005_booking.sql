-- Booking: agency settings, sales agents, their calendar and visits.
create extension if not exists btree_gist;  -- "=" inside exclusion constraints

create table public.agencies (
    agency_id         integer generated always as identity primary key,
    name              text not null unique,
    timezone          text not null default 'Europe/Madrid',
    visit_minutes     integer not null default 30 check (visit_minutes > 0),
    min_lead_minutes  integer not null default 120 check (min_lead_minutes >= 0),
    hold_minutes      integer not null default 5 check (hold_minutes > 0)
);

create table public.sales_agents (
    agent_id  integer generated always as identity primary key,
    name      text not null unique,
    active    boolean not null default true
);

-- Weekly pattern, in the agency's local time.
create table public.agent_shifts (
    agent_id    integer not null references public.sales_agents on delete cascade,
    weekday     integer not null check (weekday between 1 and 7),  -- ISO: 1 = Monday
    start_time  time not null,
    end_time    time not null check (end_time > start_time),
    primary key (agent_id, weekday, start_time)
);

create table public.time_off (
    time_off_id  integer generated always as identity primary key,
    agent_id     integer not null references public.sales_agents on delete cascade,
    period       tstzrange not null check (not isempty(period))
);

-- A hold is a visit with status 'held'. Expired holds must be marked 'expired' before booking:
-- the constraints below cannot look at the current time.
create table public.visits (
    visit_id         uuid primary key default gen_random_uuid(),
    listing_id       text not null references public.listings,
    agent_id         integer not null references public.sales_agents,
    period           tstzrange not null check (not isempty(period)),
    status           text not null check (status in ('held', 'confirmed', 'cancelled', 'expired')),
    hold_expires_at  timestamptz,
    created_at       timestamptz not null default now(),
    check (status <> 'held' or hold_expires_at is not null),
    constraint visits_agent_no_overlap
        exclude using gist (agent_id with =, period with &&) where (status in ('held', 'confirmed')),
    constraint visits_listing_no_overlap
        exclude using gist (listing_id with =, period with &&) where (status in ('held', 'confirmed'))
);

alter table public.agencies enable row level security;
alter table public.sales_agents enable row level security;
alter table public.agent_shifts enable row level security;
alter table public.time_off enable row level security;
alter table public.visits enable row level security;

-- Test data: Monday to Friday 10:00-19:00, Saturday 10:00-14:00.
insert into public.agencies (name) values ('Urban Nest Barcelona');
insert into public.sales_agents (name) values ('Marta Soler'), ('Jordi Vidal'), ('Laura Puig');
insert into public.agent_shifts (agent_id, weekday, start_time, end_time)
select agent_id, day, time '10:00', case when day = 6 then time '14:00' else time '19:00' end
from public.sales_agents, generate_series(1, 6) as day;
