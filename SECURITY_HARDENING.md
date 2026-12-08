# ReelsPilot security hardening — review notes

## Scope and safety

This branch is based on `main`. It does not change the deployed Render or Netlify service, Supabase production data, OAuth credentials, or social publishing credentials. The SQL migration is a proposal only; it has not been applied to Supabase.

## Changes prepared on this branch

- Disable FastAPI Swagger, ReDoc, and OpenAPI endpoints by default. Set `ENABLE_API_DOCS=true` only in a trusted development environment.
- Add API response headers: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control`, and HSTS when the request is HTTPS behind Render.
- Replace the OAuth state SELECT-then-DELETE sequence with a PostgreSQL `DELETE ... RETURNING` RPC, so a callback state can be consumed only once.
- Add a database-backed, atomic per-user API rate limiter. High-cost generation/retry/OAuth-start routes have a tighter limit than normal authenticated API routes.
- Add an atomic worker job-claim RPC so overlapping worker runs cannot both claim the same queued generation job.
- Scope worker job status updates by both job ID and user ID.
- Add regression tests for response headers, docs exposure, and OAuth state consumption.
- Add CI checks for Bandit, pip-audit, and CodeQL (Python and JavaScript).

## Required migration before deploying this branch

Review and apply `supabase/security_hardening_migration.sql` in the Supabase SQL editor before deploying code that calls its RPCs. It creates service-role-only functions and a service-role-only rate-limit table. The migration has not been run or validated against the live database in this audit.

## Items that still require verification or follow-up

1. Confirm the actual Render deployed branch and commit. The repository's `render.yaml` points at `saas-web-app`, while `main` is 45 commits ahead. The live API previously exposed Autopilot routes that were absent from the checked `saas-web-app` source. Do not merge or deploy until this drift is explained.
2. The existing generation daily/active quota checks are still a read-then-insert sequence. The new request rate limiter reduces abuse but does not make those quotas transactionally race-proof. Complete that fix only after confirming the live schema and migration history.
3. Verify production Supabase RLS and Storage policies from policy metadata without reading user rows.
4. Verify live Netlify response headers and investigate the previously observed frontend 503 responses.
5. Run the new CI workflow and full regression suite. No successful run has yet been observed for this branch.
6. Perform a full secret-history scan and verify dependency versions/lock strategy.

## Deployment order when approved

1. Confirm the real production source branch and commit.
2. Review and apply the SQL migration.
3. Deploy the matching backend/frontend source to a preview or staging environment.
4. Run authentication, workspace isolation, OAuth reconnect, generation, scheduling, approval, Instagram, and YouTube regression tests.
5. Only then approve a production deployment.
