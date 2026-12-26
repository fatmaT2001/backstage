-- Three sample training agents with sessions, reports and transcripts for one user, to see how
-- the pages look. Put your email below and run it in the Supabase SQL Editor.
-- remove_sample_data.sql takes all of it out.
do $$
declare
  owner_email text := 'you@example.com';
  owner_id uuid;
  sample record;
  session_conversation_id uuid;
  line jsonb;
  line_number integer;
begin
  select id into owner_id from public.users where email = owner_email;
  if owner_id is null then
    raise exception 'No Backstage user has the email %. Sign in once, then run this again.', owner_email;
  end if;

  insert into public.training_agents
    (id, user_id, slot, name, role, persona, scenario, difficulty, training_objectives, language, created_at)
  values
    (
      '00000000-0000-4000-8000-000000000101',
      owner_id,
      1,
      'Omar',
      'Senior AI Engineer',
      'Curious and direct. Speaks calmly, asks short follow-up questions and waits for you to finish.',
      'A technical interview for a machine learning engineer role at a fintech company.',
      'hard',
      '[{"title": "Explain a design choice"}, {"title": "Handle a follow-up question"}, {"title": "Admit what you don’t know"}]',
      'English',
      now() - interval '6 days'
    ),
    (
      '00000000-0000-4000-8000-000000000102',
      owner_id,
      2,
      'Lina',
      'Hiring manager',
      'Warm but firm about the budget. Mixes Arabic and English like most people in the office.',
      'Negotiating the salary for a job offer you already want to accept.',
      'medium',
      '[{"title": "Justify your salary request"}, {"title": "Respond to a counteroffer"}]',
      'Arabic',
      now() - interval '5 days'
    ),
    (
      '00000000-0000-4000-8000-000000000103',
      owner_id,
      3,
      'Karim',
      'Team lead',
      'Friendly and patient. Gets defensive when feedback feels personal.',
      'Giving a teammate difficult feedback about missed deadlines.',
      'easy',
      '[{"title": "Describe the impact, not the person"}]',
      'English',
      now() - interval '4 days'
    );

  for sample in
    select *
    from (values
      (
        '00000000-0000-4000-8000-000000000101'::uuid,
        1,
        now() - interval '3 days',
        7,
        'completed',
        '{
          "summary": "You described the system clearly but rushed past the trade-offs.",
          "training_objectives": [
            {"title": "Explain a design choice", "score": 60, "what_worked": null, "what_to_improve": "Name the alternative you rejected and why.", "you_said": null, "try_instead": null},
            {"title": "Handle a follow-up question", "score": 70, "what_worked": null, "what_to_improve": "Pause before answering; you started before the question ended.", "you_said": null, "try_instead": null},
            {"title": "Admit what you don’t know", "score": 65, "what_worked": null, "what_to_improve": "Say what you would check instead of guessing.", "you_said": null, "try_instead": null}
          ],
          "recommendations": [],
          "overall_score": 65
        }'::jsonb,
        '[
          ["assistant", "Hi, I’m Omar. Thanks for making time today. Walk me through how you would serve a fraud detection model."],
          ["user", "Sure. I’d put the model behind an API, with a cache in front for repeated requests."],
          ["assistant", "Why a cache?"],
          ["user", "Most transactions come from returning customers, so a lot of the features repeat. It cuts latency."],
          ["assistant", "What happens when a cached score is stale?"],
          ["user", "Hmm, I guess we would set a short expiry? Maybe five minutes."],
          ["assistant", "Okay. How would you know the model is getting worse over time?"],
          ["user", "I’d look at the accuracy, I think."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000101'::uuid,
        2,
        now() - interval '1 day',
        9,
        'completed',
        '{
          "summary": "Stronger trade-offs. The interviewer never pushed back, so one objective wasn’t tested.",
          "training_objectives": [
            {"title": "Explain a design choice", "score": 78, "what_worked": null, "what_to_improve": "Good comparison of batch and online scoring.", "you_said": null, "try_instead": null},
            {"title": "Handle a follow-up question", "score": 66, "what_worked": null, "what_to_improve": "Answer the question asked before adding context.", "you_said": null, "try_instead": null},
            {"title": "Admit what you don’t know", "score": null, "what_worked": null, "what_to_improve": null, "you_said": null, "try_instead": null}
          ],
          "recommendations": [],
          "overall_score": 72
        }'::jsonb,
        '[
          ["assistant", "Tell me how you would choose between batch and online scoring."],
          ["user", "Batch is cheaper and simpler. Online is needed when the decision happens during the payment, like fraud."],
          ["assistant", "So which one here?"],
          ["user", "Online for the payment decision, and a nightly batch job for the customer risk features."],
          ["assistant", "Why split it like that?"],
          ["user", "The payment can’t wait, but the risk features change slowly, so recomputing them nightly saves a lot."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000101'::uuid,
        3,
        now() - interval '90 minutes',
        8,
        'completed',
        null,
        '[
          ["assistant", "Let’s talk about monitoring."],
          ["user", "I’d track drift on the input features first, then the approval rate per day."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000102'::uuid,
        1,
        now() - interval '1 day' + interval '1 hour',
        6,
        'completed',
        '{
          "summary": "The conversation ended before the salary came up.",
          "training_objectives": [
            {"title": "Justify your salary request", "score": null, "what_worked": null, "what_to_improve": null, "you_said": null, "try_instead": null},
            {"title": "Respond to a counteroffer", "score": null, "what_worked": null, "what_to_improve": null, "you_said": null, "try_instead": null}
          ],
          "recommendations": [],
          "overall_score": null
        }'::jsonb,
        '[
          ["assistant", "أهلاً! مبروك على العرض. Any questions before we finalize?"],
          ["user", "Thank you! عندي سؤال عن الـ start date الأول."],
          ["assistant", "أكيد، we were thinking the first of next month. Does that work?"],
          ["user", "ممكن نخليها بعد أسبوعين؟ I need to finish a project at my current job."],
          ["assistant", "That should be fine. هنأكد مع الـ HR ونبعتلك العقد."],
          ["user", "تمام، شكراً جداً."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000102'::uuid,
        2,
        now() - interval '2 hours',
        2,
        'abandoned',
        null,
        '[
          ["assistant", "أهلاً تاني! نكمل كلامنا عن العرض؟"],
          ["user", "أيوه، I wanted to talk about the base salary."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000103'::uuid,
        1,
        now() - interval '3.5 days',
        5,
        'completed',
        '{
          "summary": "You opened well, then blamed the delays on Karim instead of describing them.",
          "training_objectives": [
            {"title": "Describe the impact, not the person", "score": 74, "what_worked": null, "what_to_improve": "Say what the delay changed for the client, not what Karim did wrong.", "you_said": null, "try_instead": null}
          ],
          "recommendations": [],
          "overall_score": 74
        }'::jsonb,
        '[
          ["user", "Hey Karim, do you have a few minutes? I want to talk about the last two deadlines."],
          ["assistant", "Okay… is something wrong?"],
          ["user", "You missed both of them, and it made us look bad."],
          ["assistant", "That’s not fair. I had three other things on my plate."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000103'::uuid,
        2,
        now() - interval '3 days',
        5,
        'completed',
        '{
          "summary": "Calmer, and you asked what got in the way.",
          "training_objectives": [
            {"title": "Describe the impact, not the person", "score": 78, "what_worked": null, "what_to_improve": "Good question about what got in the way. Name the impact first.", "you_said": null, "try_instead": null}
          ],
          "recommendations": [],
          "overall_score": 78
        }'::jsonb,
        '[
          ["user", "I want to understand what got in the way of the last two deadlines."],
          ["assistant", "Honestly, I’ve had too many things on my plate."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000103'::uuid,
        3,
        now() - interval '2.5 days',
        5,
        'completed',
        '{
          "summary": "You named the impact on the client clearly.",
          "training_objectives": [
            {"title": "Describe the impact, not the person", "score": 82, "what_worked": null, "what_to_improve": "Clear impact. Agree on a next step before you end.", "you_said": null, "try_instead": null}
          ],
          "recommendations": [],
          "overall_score": 82
        }'::jsonb,
        '[
          ["user", "The release slipped twice, and the client had to move their launch."],
          ["assistant", "I didn’t know they moved the launch."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000103'::uuid,
        4,
        now() - interval '2 days',
        5,
        'completed',
        '{
          "summary": "Clear impact and a shared plan for the next release.",
          "training_objectives": [
            {"title": "Describe the impact, not the person", "score": 86, "what_worked": null, "what_to_improve": "Well done. Keep the same calm tone when he pushes back.", "you_said": null, "try_instead": null}
          ],
          "recommendations": [],
          "overall_score": 86
        }'::jsonb,
        '[
          ["user", "The client had to move their launch. Can we plan the next release together?"],
          ["assistant", "Yes, that would help. I can flag risks earlier."]
        ]'::jsonb
      ),
      (
        '00000000-0000-4000-8000-000000000103'::uuid,
        5,
        now() - interval '1.5 days',
        5,
        'completed',
        '{
          "summary": "Your best take: specific, calm and focused on what happens next.",
          "training_objectives": [
            {"title": "Describe the impact, not the person", "score": 90, "what_worked": null, "what_to_improve": "Specific and kind. This is ready for the real conversation.", "you_said": null, "try_instead": null}
          ],
          "recommendations": [],
          "overall_score": 90
        }'::jsonb,
        '[
          ["user", "The client moved their launch after the second slip. What would help you flag risks earlier?"],
          ["assistant", "A short check-in on Wednesdays would make it easier to raise them."]
        ]'::jsonb
      )
    ) as samples (agent_id, slot, started_at, minutes, status, report, lines)
  loop
    insert into public.conversations (user_id, type, title, created_at, updated_at)
    values (owner_id, 'role_playing', 'Session ' || lpad(sample.slot::text, 2, '0'), sample.started_at, sample.started_at)
    returning id into session_conversation_id;

    insert into public.training_sessions (agent_id, conversation_id, slot, status, started_at, ended_at, report)
    values (
      sample.agent_id,
      session_conversation_id,
      sample.slot,
      sample.status,
      sample.started_at,
      sample.started_at + make_interval(mins => sample.minutes),
      sample.report
    );

    line_number := 0;
    for line in select value from jsonb_array_elements(sample.lines) loop
      insert into public.messages (conversation_id, role, content, modality, created_at)
      values (session_conversation_id, line ->> 0, line ->> 1, 'voice', sample.started_at + line_number * interval '30 seconds');
      line_number := line_number + 1;
    end loop;
  end loop;
end;
$$;
