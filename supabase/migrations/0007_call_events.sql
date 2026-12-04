-- Inspectable log of talker <-> worker events. No transcripts or personal data.
create table public.call_events (
    event_id   bigint generated always as identity primary key,
    call_id    uuid not null,
    task_id    uuid,
    seq        integer not null,
    kind       text not null check (kind in ('caller_said', 'task_requested', 'progress',
                   'needs_info', 'result', 'error', 'superseded', 'spoken')),
    payload    jsonb not null default '{}',
    created_at timestamptz not null default now(),
    unique (call_id, seq)
);

alter table public.call_events enable row level security;
