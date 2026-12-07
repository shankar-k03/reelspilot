-- ReelsPilot AI Autopilot settings.
-- Run once in the ReelsPilot Supabase SQL Editor.
alter table public.reelspilot_profiles
  add column if not exists autopilot_enabled boolean not null default false,
  add column if not exists autopilot_topic text not null default '',
  add column if not exists autopilot_category text not null default 'psychology',
  add column if not exists autopilot_frequency_hours integer not null default 24,
  add column if not exists autopilot_auto_publish boolean not null default false;

alter table public.reelspilot_profiles
  drop constraint if exists reelspilot_profiles_autopilot_frequency_check;
alter table public.reelspilot_profiles
  add constraint reelspilot_profiles_autopilot_frequency_check
  check (autopilot_frequency_hours in (8,12,24,48,168));
