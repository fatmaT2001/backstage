create or replace function public.reject_change()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  raise exception '%', tg_argv[0] using errcode = 'check_violation';
end;
$$;

create trigger conversations_keep_owner_and_type
  before update on public.conversations
  for each row
  when (old.user_id is distinct from new.user_id or old.type is distinct from new.type)
  execute function public.reject_change('A conversation''s owner and type cannot change.');

create trigger training_agents_keep_owner
  before update on public.training_agents
  for each row
  when (old.user_id is distinct from new.user_id)
  execute function public.reject_change('A training agent''s owner cannot change.');

create or replace function public.check_training_objectives()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  objective jsonb;
begin
  -- Anything but an array fails the table's own check.
  if jsonb_typeof(new.training_objectives) <> 'array' then
    return new;
  end if;
  for objective in select value from jsonb_array_elements(new.training_objectives) loop
    if jsonb_typeof(objective -> 'title') is distinct from 'string'
      or btrim(objective ->> 'title') = '' then
      raise exception 'Each training objective needs a title.' using errcode = 'check_violation';
    end if;
  end loop;
  return new;
end;
$$;

create trigger training_agents_check_objectives
  before insert or update of training_objectives on public.training_agents
  for each row execute function public.check_training_objectives();

-- A report keeps the agent's objectives, in order, each with feedback and a whole score from
-- 0 to 100, or a null score when the session gave no chance to show it. The overall score is the
-- average of the scores given, rounded half up, or null when none were given.
create or replace function public.check_training_session()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  objectives jsonb;
  assessment jsonb;
  objective_index integer := 0;
  score numeric;
  assessed_count integer := 0;
  score_total numeric := 0;
  expected_overall_score jsonb := 'null'::jsonb;
  is_valid boolean := true;
begin
  select agent.training_objectives
    into objectives
    from public.training_agents agent
    join public.conversations conversation on conversation.user_id = agent.user_id
   where agent.id = new.agent_id
     and conversation.id = new.conversation_id
     and conversation.type = 'role_playing';
  if not found then
    raise exception 'A session needs a role-playing conversation of its agent''s owner.'
      using errcode = 'check_violation';
  end if;

  if new.report is null then
    return new;
  end if;

  if jsonb_typeof(new.report) <> 'object'
    or jsonb_typeof(new.report -> 'summary') is distinct from 'string'
    or jsonb_typeof(new.report -> 'training_objectives') is distinct from 'array'
    or not new.report ? 'overall_score' then
    is_valid := false;
  elsif (select count(*) from jsonb_object_keys(new.report)) <> 3
    or jsonb_array_length(new.report -> 'training_objectives') <> jsonb_array_length(objectives) then
    is_valid := false;
  end if;

  if is_valid then
    for assessment in select value from jsonb_array_elements(new.report -> 'training_objectives') loop
      if jsonb_typeof(assessment) <> 'object'
        or assessment -> 'title' is distinct from objectives -> objective_index -> 'title'
        or jsonb_typeof(assessment -> 'feedback') is distinct from 'string'
        or not assessment ? 'score' then
        is_valid := false;
      elsif (select count(*) from jsonb_object_keys(assessment)) <> 3 then
        is_valid := false;
      elsif jsonb_typeof(assessment -> 'score') = 'number' then
        score := (assessment ->> 'score')::numeric;
        if score < 0 or score > 100 or score <> trunc(score) then
          is_valid := false;
        end if;
        assessed_count := assessed_count + 1;
        score_total := score_total + score;
      elsif jsonb_typeof(assessment -> 'score') <> 'null' then
        is_valid := false;
      end if;
      exit when not is_valid;
      objective_index := objective_index + 1;
    end loop;
  end if;

  if is_valid and assessed_count > 0 then
    expected_overall_score := to_jsonb(round(score_total / assessed_count));
  end if;
  if not is_valid or new.report -> 'overall_score' <> expected_overall_score then
    raise exception 'The report does not match the agent''s training objectives.'
      using errcode = 'check_violation';
  end if;
  return new;
end;
$$;

create trigger training_sessions_check
  before insert or update of agent_id, conversation_id, report on public.training_sessions
  for each row execute function public.check_training_session();

-- Deleting a session takes its transcript with it. General conversations stay.
create or replace function public.delete_session_conversation()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  delete from public.conversations
   where id = old.conversation_id
     and type = 'role_playing';
  return old;
end;
$$;

create trigger training_sessions_delete_conversation
  after delete on public.training_sessions
  for each row execute function public.delete_session_conversation();
