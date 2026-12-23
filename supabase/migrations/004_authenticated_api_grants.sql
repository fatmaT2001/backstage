-- Supabase may grant new tables to every API role by default. Only reads stay open, so the
-- browser cannot create agents, write reports or change slots.
revoke all on table
  public.users,
  public.conversations,
  public.messages,
  public.training_agents,
  public.training_sessions
from anon, authenticated;

grant select on table
  public.users,
  public.conversations,
  public.messages,
  public.training_agents,
  public.training_sessions
to authenticated;
