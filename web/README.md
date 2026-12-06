# ReelsPilot Studio web application

This is the multi-user SaaS web interface and API foundation for ReelsPilot. It is intentionally separate from the existing Streamlit analytics page so the proven video-generation/publishing scripts can be retained and migrated incrementally.

## Architecture

- Browser: Supabase Auth session + ReelsPilot Studio interface.
- API: FastAPI validates each Supabase access token, then uses a server-only Supabase key.
- Social connections: Meta and Google OAuth run through the API. Provider tokens are encrypted at rest with Fernet and never returned to the browser.
- Database: `supabase/saas_schema.sql` creates user-owned content/jobs/profile data, server-only OAuth connections, and user ownership on the existing publishing queue.
- Media: private `reels-queue` bucket with user-id-prefixed paths.

## Local setup (Windows PowerShell)

1. Run `Copy-Item web/.env.example web/.env` from the repository root and fill in `web/.env`.
2. Generate the encryption key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` and paste it into `OAUTH_ENCRYPTION_KEY`.
3. Run `powershell -ExecutionPolicy Bypass -File .\\web\\run-local.ps1`. It creates the virtual environment, installs requirements, writes the ignored browser config file, and opens the local Studio and API windows.

## Manual local setup

1. Apply `supabase/saas_schema.sql` in a **dedicated ReelsPilot Supabase project**. Do not run it in the ImportProfit AGENT project.
2. Copy `web/config.example.js` to `web/config.js` and set the Supabase project URL, publishable key, and API URL.
3. Create a Python virtual environment and install the repository requirements.
4. Set the server environment variables in the API process.
5. Start the API from the repository root: `uvicorn web.server:app --host 127.0.0.1 --port 8000`.
6. Serve the web folder with a local static server, e.g. `python -m http.server 5500 --directory web`, then open `http://127.0.0.1:5500`.

## Required server environment

- `SUPABASE_URL`
- `SUPABASE_SECRET_KEY` (server only; never expose in browser config)
- `PUBLIC_APP_URL` (for example `http://127.0.0.1:5500`)
- `API_PUBLIC_URL` (for example `http://127.0.0.1:8000`)
- `OAUTH_ENCRYPTION_KEY` (Fernet key; generate with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`)
- `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`
- `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`
- `NVIDIA_API_KEY`, `CLOUDFLARE_AI_URL` for generation workers

Set the following OAuth callback URLs in the Meta and Google developer consoles:
- `{API_PUBLIC_URL}/api/oauth/instagram/callback`
- `{API_PUBLIC_URL}/api/oauth/youtube/callback`

The Meta app must be configured for the Instagram API with Facebook Login and approved permissions for the intended users. Google OAuth needs YouTube upload and YouTube Analytics read scopes. Provider review, account eligibility, quotas and API policies are controlled by Meta/Google.

## Current boundaries

The Studio UI includes authentication, workspace navigation, content creation, video review/approval, private previews, channel management and analytics. The API validates Supabase sessions, encrypts provider credentials at rest, stores user-specific OAuth connections, and exposes owner-scoped workspace operations. The scheduled multi-tenant worker processes generation jobs, moves rendered videos to owner review, and publishes only after explicit approval. It recovers stale generation jobs, limits generation to two queued jobs per workspace and four requests per UTC day, and processes a bounded number of uploads per scheduled run. The legacy single-account workflow is restricted to queue rows with no user_id, so it cannot process SaaS customer rows. Run the validation workflow and test with two separate test accounts before enabling customer onboarding.

Deployment is deliberately not part of this work.
