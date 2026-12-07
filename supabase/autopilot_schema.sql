-- ReelsPilot AI Autopilot schedule settings.
-- Run once in the ReelsPilot Supabase SQL Editor.
alter table public.reelspilot_profiles
  add column if not exists autopilot_enabled boolean not null default false,
  add column if not exists autopilot_topic text not null default '',
  add column if not exists autopilot_category text not null default 'psychology',
  add column if not exists autopilot_daily_video_count integer not null default 2,
  add column if not exists autopilot_publish_times text[] not null default array['09:00','18:00']::text[],
  add column if not exists autopilot_timezone text not null default 'Asia/Kolkata',
  add column if not exists autopilot_last_slot text,
  add column if not exists autopilot_auto_publish boolean not null default false;

alter table public.reelspilot_profiles
  drop constraint if exists reelspilot_profiles_autopilot_daily_video_count_check;
alter table public.reelspilot_profiles
  add constraint reelspilot_profiles_autopilot_daily_video_count_check
  check (autopilot_daily_video_count between 1 and 5);

-- Keep the legacy interval column if it exists; the new scheduler uses exact local times.
