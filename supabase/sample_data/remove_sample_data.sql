-- Removes the agents add_sample_data.sql added. Their sessions, reports and transcripts go with them.
delete from public.training_agents
where id in (
  '00000000-0000-4000-8000-000000000101',
  '00000000-0000-4000-8000-000000000102',
  '00000000-0000-4000-8000-000000000103'
);
