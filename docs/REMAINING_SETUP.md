# ReelsPilot — remaining external setup

The repository-side analytics foundation is implemented separately from publishing.
No publishing workflow is triggered by analytics collection.

## Analytics activation (do later)

1. Run `supabase/analytics_schema.sql` once in the Supabase SQL Editor.
2. Re-authorize the Instagram token with the Meta permissions required for media insights.
3. Re-authorize the YouTube refresh token with `https://www.googleapis.com/auth/yt-analytics.readonly`.
4. Add a separate scheduled/manual analytics workflow that runs `python analytics_collector.py`.
5. Confirm the returned metrics for a real published post before enabling a daily schedule.

The collector reads published media only. It does not upload, publish, delete, or change queue status. Meta may expose different insight metrics by account type, media type, and Graph API version; API errors are stored per platform and do not mark a Reel as failed.

## Operational boundaries

- The daily publishing workflow and its 9:00 AM / 6:00 PM IST schedule are unchanged.
- Do not retry a publication whose state is `publish_uncertain` automatically. Verify the post in the platform first to avoid duplicate publishing.
- Cloud source videos are retained until both Instagram and YouTube publication are confirmed; cleanup is retried for eligible historical records.
- Cloudflare video generation still requires a deployed Worker/endpoint in `CLOUDFLARE_AI_URL`; repository code cannot deploy that external service or supply its credentials.
- Token rotation and account authorization require the account owner. Never commit API keys or tokens.
