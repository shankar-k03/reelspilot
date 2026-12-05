# ReelsPilot — setup guide

ReelsPilot is a GitHub Actions project that researches an educational topic, writes a short script, generates photorealistic scenes with sketch annotations, narration/subtitles/music, stores the finished MP4 in Supabase, and publishes it to an Instagram Professional account.

This guide is for **your own fork and your own accounts**. Running someone else's copy does not publish to your Instagram. Each person must configure their own API credentials and Instagram account.

> **Project status:** This repository is an evolving project. The publishing pipeline has been tested by the maintainer, but a first-time setup on a different account is not guaranteed to work without adapting the external services. Read the limitations below before enabling the schedule.

## 1. What you need

Create or have access to:

- A GitHub account.
- An Instagram **Professional** account (Business or Creator) linked to a Facebook Page. This implementation uses the Instagram API with Facebook Login and `graph.facebook.com`.
- A Meta developer app and a Page access token with the permissions required for Instagram publishing.
- A Supabase project.
- An NVIDIA API key for the script/research model.
- A Cloudflare Worker or compatible image endpoint for scene illustrations. The endpoint must accept JSON containing a `prompt` and return a base64-encoded image (or a data URL containing base64 image data). The Worker adapter itself is not included in this repository yet; you must deploy/configure a compatible endpoint.
- FFmpeg is installed automatically in the GitHub Actions workflow.
- At least one MP3 file in the `music/` folder. Only use music you have permission to publish.

Some providers may have free tiers, usage limits, or change their pricing. Check their current terms before using them.

## 2. Fork the repository

1. Open [the ReelsPilot repository](https://github.com/shankar-k03/reelspilot).
2. Click **Fork** and create a copy under your own GitHub account.
3. Open your fork, not the original repository.
4. Go to **Settings → Actions → General** and make sure GitHub Actions are allowed for your fork.
5. Do not add your credentials to the original repository, source files, commits, issues, or screenshots.

All publishing workflows should run from your fork. You are responsible for your own API usage and Instagram account.

## 3. Prepare Supabase

1. Create a Supabase project.
2. Open **SQL Editor → New query**.
3. Run this SQL to create the queue table used by the current code:

```sql
create table if not exists public.reelspilot_queue (
  id text primary key,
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
  youtube_published_at timestamptz
);

-- Also upgrades an existing Instagram-only queue table safely.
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
```

4. Open **Storage** and create a bucket named exactly `reels-queue`.
5. Keep the bucket **private**. ReelsPilot creates a temporary signed URL when it needs Instagram to fetch the video.
6. Copy your project URL and server-side secret key. Use the current Supabase secret/service-role key appropriate for your project. Never put this key in browser code or publish it.

If you already created the queue table before YouTube publishing was added, run the idempotent migration in [`supabase/queue_schema.sql`](../supabase/queue_schema.sql) in the Supabase SQL Editor. It adds the YouTube queue columns without deleting existing Instagram records.

The workflow uses the environment variable name `SUPABASE_SECRET_KEY`.

## 4. Prepare Instagram / Meta

1. Switch your Instagram account to **Business** or **Creator**.
2. Link it to a Facebook Page you manage.
3. Create/configure a Meta developer app for the Instagram API with Facebook Login.
4. Generate a Page access token for the Page linked to your Instagram Professional account.
5. Make sure the app and token have the permissions needed for the endpoints used by this project. Common permissions for this Facebook Login flow include `pages_show_list`, `pages_read_engagement`, `instagram_basic`, and `instagram_content_publish`. Meta may require app review or business verification depending on how you use the app and who uses it.
6. Find the **Instagram Professional Account ID** linked to the Page. This is not necessarily the Facebook Page ID.
7. Keep the Page access token private. Tokens can expire or be revoked; check and renew them when Meta reports an authentication error.

Useful reference: [Meta Instagram API documentation](https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api).

## 5. Get the AI service credentials

### NVIDIA

1. Create an account at [NVIDIA Developer](https://build.nvidia.com/).
2. Create an API key for the NVIDIA API service used by the project.
3. Store it as a GitHub Actions secret named `NVIDIA_API_KEY`.

The current default model is configured in the source code. Model availability and free usage limits can change.

### Image generation endpoint

The current scene generator sends a POST request to `CLOUDFLARE_AI_URL` with a JSON body like:

```json
{"prompt":"A photorealistic cinematic scene for a vertical 9:16 educational video..."}
```

The endpoint must return the generated image as base64 text (or a base64 data URL). A normal JSON response containing an image URL is **not** compatible with the current scene generator unless you adapt the code.

Deploy your own Cloudflare Worker/image adapter, test it independently, and use its HTTPS endpoint as the `CLOUDFLARE_AI_URL` secret. Keep any provider credentials inside the Worker secrets, not in this repository.

## 6. Add GitHub Actions secrets

In your fork, open **Settings → Secrets and variables → Actions → New repository secret**.

Add these secrets one at a time:

| Secret name | Value |
|---|---|
| `SUPABASE_URL` | Your Supabase project URL |
| `SUPABASE_SECRET_KEY` | Your Supabase server-side secret/service-role key |
| `INSTAGRAM_ACCESS_TOKEN` | Your own Page access token for the linked Instagram account |
| `INSTAGRAM_USER_ID` | Your numeric Instagram Professional Account ID |
| `YOUTUBE_CLIENT_ID` | OAuth client ID for your YouTube upload project |
| `YOUTUBE_CLIENT_SECRET` | OAuth client secret for that project |
| `YOUTUBE_REFRESH_TOKEN` | Refresh token authorized with the YouTube upload scope |
| `NVIDIA_API_KEY` | Your NVIDIA API key |
| `CLOUDFLARE_AI_URL` | Your compatible HTTPS image-generation Worker endpoint |

Do not copy another user's secrets. Do not add real values to `.env`, README files, workflow YAML, or Python source. The daily workflow also defines the Graph API version in its YAML; check Meta's current supported version before upgrading it.

## 7. Check your music

The renderer selects an MP3 from `music/`. Add a track that you own or are licensed to use for Instagram publishing. Check the licence permits both use in videos and redistribution if you commit the file to a public repository. Do not assume a track is free just because it is downloadable.

## 8. Run a manual test

1. Open **Actions** in your fork.
2. Select **Check Instagram Token** and click **Run workflow**. Confirm the token check succeeds.
3. Select **ReelsPilot Daily Automation** and click **Run workflow**.
4. Open the run and inspect the logs for research, video generation, Supabase upload, queue processing, and Instagram publishing.
5. Confirm the Reel appears on your own Instagram profile.
6. Confirm the queue row is marked `published` and contains the Instagram media ID/permalink before assuming the upload completed.

**Important:** A green GitHub Actions badge alone is not proof that a Reel was published. Inspect the logs and the Instagram profile. The project's error-reporting behaviour is still being improved.

## 9. Automatic schedule

The included workflow is configured for:

- 9:00 AM India Standard Time — `03:30 UTC`
- 6:00 PM India Standard Time — `12:30 UTC`

GitHub Actions uses UTC for cron schedules. You can edit `.github/workflows/daily.yml` in your fork to change the times. Scheduled workflows can be delayed by GitHub and may be subject to repository/account limits.

Do not enable the schedule until a manual run has successfully published to your own account.

## 10. Security and privacy

- **Fork first.** Never run your personal credentials in the maintainer's repository.
- Each user must create and store their own secrets in their own fork.
- GitHub does not pass repository secrets to workflows triggered by pull requests from forks. Do not weaken that protection to make a contributor workflow work.
- Anyone with write access to a repository may be able to change workflows that use its secrets. Only grant write access to people you trust.
- Never print tokens, keys, signed video URLs, or full environment variables in logs.
- Do not commit Supabase keys, Meta tokens, NVIDIA keys, Worker credentials, generated private videos, or personal data.
- Use least-privilege credentials and rotate any secret that may have been exposed.
- Review third-party GitHub Actions and dependencies before trusting them.

References: [GitHub Actions secrets](https://docs.github.com/en/actions/security-for-github-actions/security-guides/using-secrets-in-github-actions) · [GitHub Actions security](https://docs.github.com/en/actions/reference/security/secure-use).

## 11. Troubleshooting

| Symptom | What to check |
|---|---|
| Instagram token error / OAuth code 190 | Generate a valid Page access token again and update `INSTAGRAM_ACCESS_TOKEN`. |
| Instagram says user ID is invalid | Use the Instagram Professional Account ID, not the Facebook Page ID. |
| Supabase 401/403 | Check project URL, server-side key, table name, and bucket permissions. |
| Bucket/file not found | Confirm the private bucket is named `reels-queue`. |
| Scene generation fails | Confirm `CLOUDFLARE_AI_URL` is HTTPS and returns base64 image data in the expected format. |
| NVIDIA authentication or model error | Check the API key, model availability, and provider limits. |
| No Reel due for processing | Check today's queue row, scheduled date, time slot, and status. |
| Workflow is green but no Reel appears | Read the publishing logs and verify directly on Instagram; a green run is not sufficient proof. |

For a failed or uncertain publish, do not blindly reset the queue to `pending`: first check Instagram to make sure the Reel was not already published. This avoids accidental duplicates.

## 12. Current limitations

- The Cloudflare image-generation Worker adapter is not included; each user must supply a compatible endpoint.
- Meta token creation/renewal is manual; the workflow cannot guarantee a token will never expire.
- Research source matching checks bibliographic records. It does not independently prove every generated statement or interpretation is correct. Review educational claims before publishing.
- GitHub Actions schedules are not guaranteed to start at the exact minute.
- Queue recovery and workflow failure reporting are still being improved.
- This repository currently has no explicit open-source licence. Until the owner adds one, do not assume you have permission to redistribute or use the code commercially. The included music file may have separate rights.

## Contributing

Fork the repository, make changes in your fork, test without exposing credentials, and open a pull request. Never include tokens, API keys, private videos, or personal account data in a pull request.
