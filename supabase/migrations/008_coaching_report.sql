-- A report keeps the agent's objectives, in order. Each has a whole score from 0 to 100, or a
-- null score when the session gave no chance to show it; what worked and what to improve, each
-- text or null; and a line the user said with a better version, both text or both null. Up to
-- three recommendations follow. The overall score is the average of the scores given, rounded
-- half up, or null when none were given.
create or replace function public.check_training_session()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  objectives jsonb;
  assessment jsonb;
  recommendation jsonb;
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
    or jsonb_typeof(new.report -> 'recommendations') is distinct from 'array'
    or not new.report ? 'overall_score' then
    is_valid := false;
  elsif (select count(*) from jsonb_object_keys(new.report)) <> 4
    or jsonb_array_length(new.report -> 'training_objectives') <> jsonb_array_length(objectives)
    or jsonb_array_length(new.report -> 'recommendations') > 3 then
    is_valid := false;
  end if;

  if is_valid then
    for recommendation in select value from jsonb_array_elements(new.report -> 'recommendations') loop
      if jsonb_typeof(recommendation) <> 'string' then
        is_valid := false;
      end if;
    end loop;
  end if;

  if is_valid then
    for assessment in select value from jsonb_array_elements(new.report -> 'training_objectives') loop
      if jsonb_typeof(assessment) <> 'object' then
        is_valid := false;
      elsif (select count(*) from jsonb_object_keys(assessment)) <> 6
        or assessment -> 'title' is distinct from objectives -> objective_index -> 'title'
        or not assessment ? 'score'
        -- A missing key reads as SQL null, so it counts as neither text nor JSON null.
        or coalesce(jsonb_typeof(assessment -> 'what_worked'), '') not in ('string', 'null')
        or coalesce(jsonb_typeof(assessment -> 'what_to_improve'), '') not in ('string', 'null')
        or coalesce(jsonb_typeof(assessment -> 'you_said'), '') not in ('string', 'null')
        or jsonb_typeof(assessment -> 'try_instead') is distinct from jsonb_typeof(assessment -> 'you_said') then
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

-- Reports in the old shape go; the backend's rewrite_reports script writes them again.
update public.training_sessions set report = null where report is not null;
