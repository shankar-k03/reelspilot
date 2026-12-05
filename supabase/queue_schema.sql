-- ReelsPilot dual-platform queue migration.
-- Run once in the Supabase SQL Editor on an existing reelspilot_queue table.
-- Safe to re-run: every column uses IF NOT EXISTS.

alter table public.reelspilot_queue
  add column if not exists youtube_title text,
  add column if not exists youtube_description text,
  add column if not exists youtube_tags jsonb not null default '[]'::jsonb,
  add column if not exists youtube_status text not null default 'pending',
  add column if not exists youtube_attempts integer not null default 0,
  add column if not exists youtube_error text,
  add column if not exists youtube_video_id text,
  add column if not exists youtube_url text,
  add column if not exists youtube_published_at timestamptz;

-- Keep existing rows eligible for YouTube processing only if they have not
-- already been marked with a YouTube outcome.
update public.reelspilot_queue
set youtube_status = 'pending'
where youtube_status is null or youtube_status = '';
