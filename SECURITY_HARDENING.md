# ReelsPilot security hardening — review notes

## Scope and safety

This branch is based on `main`. It does not change the deployed Render or Netlify service, Supabase production data, OAuth credentials, or social publishing credentials. The SQL migration is a proposal only; it has not been applied to Supabase.

## Changes prepared on this branch

- Disable FastAPI Swagger, ReDoc, and OpenAPI endpoints by default. Set `ENABLE_API_DOCS=true` only in a trusted development environment.
- Add API response headers: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control`, and HSTS when the request is HTTPS behind Render.
- Replace the OAuth state SELECT-then-DELETE sequence with a PostgreSQL `DELETE ... RETURNING` RPC, so a callback state can be consumed only once.
- Add a database-backed, atomic per-user API rate limiter. High-cost generation/retry/OAuth-start routes have a tighter limit than normal authenticated API routes.
- Make the normal generation endpoint's active-job quota, daily quota, and content/job creation one transaction protected by a per-user advisory lock.
- Make retry admission transactional under the same per-user lock, with ownership, failed-state, rendered-video, attempt-count, and active-job checks.
- Add API regression tests for successful generation/retry admission, quota rejection, and missing/cross-workspace retry rejection.
- Add a Netlify `_headers` file with a restrictive CSP and browser security headers (requires Netlify publish directory `web`).
- Add an atomic worker job-claim RPC so overlapping worker runs cannot both claim the same queued generation job.
- Scope worker job status updates by both job ID and user ID.
- Add regression tests for response headers, docs exposure, and OAuth state consumption.
- Add CI checks for Bandit, pip-audit, and CodeQL (Python and JavaScript).

## Required migration before deploying this branch

Review and apply `supabase/security_hardening_migration.sql` in the Supabase SQL editor before deploying code that calls its RPCs. It creates service-role-only functions and a service-role-only rate-limit table. The migration has not been run or validated against the live database in this audit.

## Items that still require verification or follow-up

1. Confirm the actual Render deployed branch and commit. The repository's `render.yaml` points at `saas-web-app`, while `main` is 45 commits ahead. The live API previously exposed Autopilot routes that were absent from the checked `saas-web-app` source. Do not merge or deploy until this drift is explained.
2. The generation and retry endpoints now use transactional admission RPCs. These RPCs still require staging execution against the actual Supabase schema before deployment.
3. Verify production Supabase RLS and Storage policies from policy metadata without reading user rows.
4. Verify live Netlify response headers and investigate the previously observed frontend 503 responses.
5. Re-run the full security workflow after the latest API regression tests. On the preceding commit, the Python security job passed (tests, Bandit, Gitleaks, pip-audit); CodeQL was still running.
6. Perform a full secret-history scan and verify dependency versions/lock strategy.

## Deployment order when approved

1. Confirm the real production source branch and commit.
2. Review and apply the SQL migration.
3. Deploy the matching backend/frontend source to a preview or staging environment.
4. Run authentication, workspace isolation, OAuth reconnect, generation, scheduling, approval, Instagram, and YouTube regression tests.
5. Only then approve a production deployment.
