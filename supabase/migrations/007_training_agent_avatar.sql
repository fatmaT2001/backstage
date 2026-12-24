-- The partner's look, one of the avatar kit's ready-made people. Partners made before this have
-- none, and the app picks one from the name.
alter table public.training_agents add column if not exists avatar text check (
  avatar in ('mona', 'layla', 'nour', 'huda', 'tarek', 'yousef', 'omar', 'adam')
);
