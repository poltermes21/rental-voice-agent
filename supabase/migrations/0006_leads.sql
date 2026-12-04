-- Contact and rental profile of a caller, stored only when they book. No personal traits.
create table public.leads (
    lead_id             uuid primary key default gen_random_uuid(),
    phone               text not null unique check (phone ~ '^\+[0-9]{8,15}$'),
    name                text not null,
    email               text,
    move_in_date        date,
    occupants           integer check (occupants > 0),
    has_pets            boolean,
    contract_type       text check (contract_type in ('permanent', 'temporary', 'self_employed', 'other')),
    monthly_income_eur  numeric(10, 2) check (monthly_income_eur >= 0),
    consent_at          timestamptz not null,
    created_at          timestamptz not null default now(),
    updated_at          timestamptz not null default now()
);

alter table public.visits add column lead_id uuid references public.leads;
create index visits_lead_idx on public.visits (lead_id);

alter table public.leads enable row level security;
