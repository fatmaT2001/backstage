-- The browser only reads. Every write goes through the API, which connects as the database owner.
alter table public.users enable row level security;
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
alter table public.training_agents enable row level security;
alter table public.training_sessions enable row level security;

create policy "Users can read their own profile"
  on public.users for select to authenticated
  using ((select auth.uid()) = id);

create policy "Users can read their own conversations"
  on public.conversations for select to authenticated
  using ((select auth.uid()) = user_id);

create policy "Users can read messages in their own conversations"
  on public.messages for select to authenticated
  using (exists (
    select 1 from public.conversations c
    where c.id = conversation_id and c.user_id = (select auth.uid())
  ));

create policy "Users can read their own training agents"
  on public.training_agents for select to authenticated
  using ((select auth.uid()) = user_id);

create policy "Users can read sessions of their own training agents"
  on public.training_sessions for select to authenticated
  using (exists (
    select 1 from public.training_agents a
    where a.id = agent_id and a.user_id = (select auth.uid())
  ));
