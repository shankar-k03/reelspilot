-- Add the per-workspace publishing approval preference.
-- Existing workspaces default to approval required for safety.
alter table public.reelspilot_profiles
  add column if not exists approval_required boolean not null default true;
