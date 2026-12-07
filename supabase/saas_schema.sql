-- ReelsPilot multi-user SaaS foundation.
-- Apply only to a dedicated ReelsPilot Supabase project, never to ImportProfit/AGENT.
-- Existing single-owner rows are preserved with user_id NULL and are not exposed to users.

create extension if not exists pgcrypto;

create table if not exists public.reelspilot_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default '',
  workspace_name text not null default 'My creator studio',
  niche text not null default '',
  language text not null default 'English',
  tone text not null default 'cinematic',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.reelspilot_connections (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  provider text not null check (provider in ('instagram','youtube')),
  external_account_id text not null,
  account_name text not null default '',
  access_token_ciphertext text not null,
  refresh_token_ciphertext text,
  token_expires_at timestamptz,
  scopes text[] not null default '{}',
  metadata jsonb not null default '{}'::jsonb,
  connected_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(user_id, provider, external_account_id)
);
create index if not exists reelspilot_connections_user_provider_idx on public.reelspilot_connections(user_id,provider);

create table if not exists public.reelspilot_oauth_states (
  state_hash text primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  provider text not null check (provider in ('instagram','youtube')),
  created_at timestamptz not null default now(),
  expires_at timestamptz not null
);
create index if not exists reelspilot_oauth_states_expiry_idx on public.reelspilot_oauth_states(expires_at);

create table if not exists public.reelspilot_content (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null default '',
  prompt text not null,
  category text not null default 'psychology',
  style text not null default 'cinematic',
  language text not null default 'English',
  status text not null default 'queued' check (status in ('idea','queued','researching','writing','rendering','review','approved','scheduled','published','failed')),
  source_data jsonb not null default '{}'::jsonb,
  script jsonb not null default '{}'::jsonb,
  video_path text,
  scheduled_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists reelspilot_content_user_created_idx on public.reelspilot_content(user_id,created_at desc);

create table if not exists public.reelspilot_jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  content_id uuid references public.reelspilot_content(id) on delete cascade,
  job_type text not null check (job_type in ('generate','publish','analytics')),
  status text not null default 'queued' check (status in ('queued','running','succeeded','failed','cancelled')),
  payload jsonb not null default '{}'::jsonb,
  attempts integer not null default 0,
  error text,
  run_after timestamptz not null default now(),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists reelspilot_jobs_due_idx on public.reelspilot_jobs(status,run_after);

-- Preserve the current publisher queue while introducing strict user ownership.
create table if not exists public.reelspilot_queue (
  id text primary key,
  user_id uuid references auth.users(id) on delete cascade,
  content_id uuid references public.reelspilot_content(id) on delete set null,
  video_filename text not null,
  caption text not null default '',
  scheduled_date date not null,
  status text not null default 'pending',
  attempts integer not null default 0,
  storage_path text,
  public_url text,
  deleted_from_storage boolean not null default false,
  error text,
  last_attempt date,
  instagram_media_id text,
  published_at timestamptz,
  permalink text,
  youtube_title text,
  youtube_description text,
  youtube_tags jsonb not null default '[]'::jsonb,
  youtube_status text not null default 'pending',
  youtube_attempts integer not null default 0,
  youtube_error text,
  youtube_video_id text,
  youtube_url text,
  youtube_published_at timestamptz,
  created_at timestamptz not null default now()
);
alter table public.reelspilot_queue add column if not exists user_id uuid references auth.users(id) on delete cascade;
alter table public.reelspilot_queue add column if not exists content_id uuid references public.reelspilot_content(id) on delete set null;
alter table public.reelspilot_queue add column if not exists storage_path text;
alter table public.reelspilot_queue add column if not exists created_at timestamptz not null default now();
create index if not exists reelspilot_queue_user_created_idx on public.reelspilot_queue(user_id,created_at desc);
create index if not exists reelspilot_queue_due_idx on public.reelspilot_queue(user_id,scheduled_date,status,youtube_status);

create table if not exists public.reelspilot_analytics (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users(id) on delete cascade,
  reel_id text not null,
  collected_at timestamptz not null default now(),
  instagram_views bigint,
  instagram_reach bigint,
  instagram_likes bigint,
  instagram_comments bigint,
  instagram_shares bigint,
  instagram_saved bigint,
  youtube_views bigint,
  youtube_likes bigint,
  youtube_comments bigint,
  youtube_shares bigint,
  collection_error text,
  unique(user_id,reel_id)
);
alter table public.reelspilot_analytics add column if not exists user_id uuid references auth.users(id) on delete cascade;
create unique index if not exists reelspilot_analytics_user_reel_uidx on public.reelspilot_analytics(user_id,reel_id);
create index if not exists reelspilot_analytics_user_collected_idx on public.reelspilot_analytics(user_id,collected_at desc);

-- User-owned metadata/content is available only to its owner.
alter table public.reelspilot_profiles enable row level security;
alter table public.reelspilot_content enable row level security;
alter table public.reelspilot_jobs enable row level security;
alter table public.reelspilot_analytics enable row level security;
alter table public.reelspilot_queue enable row level security;

drop policy if exists "Users manage own ReelsPilot profile" on public.reelspilot_profiles;
create policy "Users manage own ReelsPilot profile" on public.reelspilot_profiles
  for all to authenticated using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users manage own ReelsPilot content" on public.reelspilot_content;
create policy "Users manage own ReelsPilot content" on public.reelspilot_content
  for all to authenticated using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);

drop policy if exists "Users read own ReelsPilot jobs" on public.reelspilot_jobs;
create policy "Users read own ReelsPilot jobs" on public.reelspilot_jobs
  for select to authenticated using ((select auth.uid()) = user_id);

drop policy if exists "Users read own ReelsPilot analytics" on public.reelspilot_analytics;
create policy "Users read own ReelsPilot analytics" on public.reelspilot_analytics
  for select to authenticated using ((select auth.uid()) = user_id);

-- Social tokens and queue records are server-only. No authenticated/anon policies.
alter table public.reelspilot_connections enable row level security;
alter table public.reelspilot_oauth_states enable row level security;
revoke all on public.reelspilot_connections, public.reelspilot_oauth_states from anon, authenticated;
revoke all on public.reelspilot_queue from anon, authenticated;
grant all on public.reelspilot_connections, public.reelspilot_oauth_states, public.reelspilot_queue to service_role;
grant select,insert,update,delete on public.reelspilot_profiles,public.reelspilot_content to authenticated;
grant select on public.reelspilot_jobs,public.reelspilot_analytics to authenticated;
grant all on public.reelspilot_profiles,public.reelspilot_content,public.reelspilot_jobs,public.reelspilot_analytics to service_role;

-- Private per-user video paths: reels-queue/<auth.uid()>/<filename>.
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
values ('reels-queue','reels-queue',false,524288000,array['video/mp4'])
on conflict (id) do update set public=false;

drop policy if exists "Users read own ReelsPilot videos" on storage.objects;
create policy "Users read own ReelsPilot videos" on storage.objects
  for select to authenticated using (bucket_id='reels-queue' and (storage.foldername(name))[1]=(select auth.uid())::text);
drop policy if exists "Users upload own ReelsPilot videos" on storage.objects;
create policy "Users upload own ReelsPilot videos" on storage.objects
  for insert to authenticated with check (bucket_id='reels-queue' and (storage.foldername(name))[1]=(select auth.uid())::text);
drop policy if exists "Users update own ReelsPilot videos" on storage.objects;
create policy "Users update own ReelsPilot videos" on storage.objects
  for update to authenticated using (bucket_id='reels-queue' and (storage.foldername(name))[1]=(select auth.uid())::text)
  with check (bucket_id='reels-queue' and (storage.foldername(name))[1]=(select auth.uid())::text);
drop policy if exists "Users delete own ReelsPilot videos" on storage.objects;
create policy "Users delete own ReelsPilot videos" on storage.objects
  for delete to authenticated using (bucket_id='reels-queue' and (storage.foldername(name))[1]=(select auth.uid())::text);

-- API access is opt-in on current Supabase projects; grant only the intended tables.
grant usage on schema public to authenticated, service_role;
