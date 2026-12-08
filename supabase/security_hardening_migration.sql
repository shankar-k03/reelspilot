-- ReelsPilot security hardening: atomically consume OAuth state once.
-- Apply in Supabase SQL Editor after reviewing the migration.
-- The function is intentionally executable only by the service role used by the API.

create or replace function public.reelspilot_consume_oauth_state(
  p_state_hash text,
  p_provider text
)
returns setof public.reelspilot_oauth_states
language sql
security definer
set search_path = public, pg_temp
as $$
  delete from public.reelspilot_oauth_states
  where state_hash = p_state_hash
    and provider = p_provider
    and expires_at > now()
  returning *;
$$;

revoke all on function public.reelspilot_consume_oauth_state(text, text) from public;
revoke all on function public.reelspilot_consume_oauth_state(text, text) from anon;
revoke all on function public.reelspilot_consume_oauth_state(text, text) from authenticated;
grant execute on function public.reelspilot_consume_oauth_state(text, text) to service_role;
