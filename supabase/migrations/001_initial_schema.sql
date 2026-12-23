create extension if not exists pgcrypto;

create table public.users (
  id uuid primary key references auth.users (id) on delete cascade,
  name text,
  email text,
  preferred_language text not null default 'en',
  long_term_memory text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.conversations (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  type text not null check (type in ('general', 'role_playing')),
  title text not null default 'New conversation',
  summary text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index conversations_user_type_updated_idx
  on public.conversations (user_id, type, updated_at desc);

create table public.messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations (id) on delete cascade,
  role text not null check (role in ('user', 'assistant', 'tool')),
  content text not null,
  modality text not null check (modality in ('voice', 'text')),
  tool_calls jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create index messages_conversation_created_idx
  on public.messages (conversation_id, created_at asc);

create table public.training_agents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users (id) on delete cascade,
  slot smallint not null check (slot between 1 and 5),
  name text not null,
  role text not null,
  persona text not null,
  scenario text not null,
  difficulty text not null check (difficulty in ('easy', 'medium', 'hard')),
  -- A case, because jsonb_array_length fails on anything but an array.
  training_objectives jsonb not null check (
    case
      when jsonb_typeof(training_objectives) = 'array'
        then jsonb_array_length(training_objectives) <= 5
      else false
    end
  ),
  language text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint training_agents_user_slot_key unique (user_id, slot)
);

create table public.training_sessions (
  id uuid primary key default gen_random_uuid(),
  agent_id uuid not null references public.training_agents (id) on delete cascade,
  -- Cascades too, so deleting a user can remove conversations and agents in either order.
  conversation_id uuid not null unique references public.conversations (id) on delete cascade,
  slot smallint not null check (slot between 1 and 5),
  status text not null default 'active' check (status in ('active', 'completed', 'abandoned')),
  started_at timestamptz not null default now(),
  ended_at timestamptz,
  duration_seconds integer generated always as (
    floor(extract(epoch from ended_at - started_at))::integer
  ) stored,
  report jsonb,
  constraint training_sessions_agent_slot_key unique (agent_id, slot),
  constraint training_sessions_times_check check (
    (status = 'active' and ended_at is null)
    or (
      status <> 'active'
      and ended_at between started_at and started_at + interval '10 minutes'
    )
  ),
  constraint training_sessions_report_check check (report is null or status <> 'active')
);

create index training_sessions_agent_started_idx
  on public.training_sessions (agent_id, started_at desc);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create trigger users_set_updated_at
  before update on public.users
  for each row execute function public.set_updated_at();

create trigger conversations_set_updated_at
  before update on public.conversations
  for each row execute function public.set_updated_at();

create trigger training_agents_set_updated_at
  before update on public.training_agents
  for each row execute function public.set_updated_at();

create or replace function public.create_profile_for_new_user()
returns trigger
language plpgsql
security definer set search_path = ''
as $$
begin
  insert into public.users (id, name, email)
  values (
    new.id,
    coalesce(new.raw_user_meta_data ->> 'full_name', new.raw_user_meta_data ->> 'name'),
    new.email
  );
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.create_profile_for_new_user();

-- People who signed in before this migration have no row yet.
insert into public.users (id, name, email)
select
  id,
  coalesce(raw_user_meta_data ->> 'full_name', raw_user_meta_data ->> 'name'),
  email
from auth.users
on conflict (id) do nothing;
