-- ReelsPilot analytics storage.
-- Run once in Supabase SQL Editor. Does not alter the publishing queue.
create table if not exists public.reelspilot_analytics (
    reel_id text primary key references public.reelspilot_queue(id) on delete cascade,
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
    collected_at timestamptz,
    collection_error text
);

create index if not exists reelspilot_analytics_collected_at_idx
    on public.reelspilot_analytics (collected_at desc);

-- Access is intended for the server-side service role key only.
alter table public.reelspilot_analytics enable row level security;
