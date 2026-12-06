# ReelsPilot

**Create and publish short educational Instagram Reels with GitHub Actions.**

ReelsPilot is an evolving automation project that researches educational topics, drafts short scripts, generates photorealistic scenes with sketch annotations, narration, subtitles and music, stores videos in Supabase, and publishes them to Instagram and YouTube.

## Start here

New users: **[Read the step-by-step setup guide](docs/SETUP_GUIDE.md)**.

The guide explains how to fork the project, configure your own Meta/Instagram account, Supabase database and storage, NVIDIA key, image-generation endpoint, GitHub Actions secrets, and daily schedule.

## ReelsPilot Studio (multi-user web app)

A separate multi-user creator workspace is being built in `web/`. It adds Supabase Auth, per-user Instagram and YouTube OAuth connections, encrypted provider credentials, private video previews, owner approval before publishing, analytics, and a scheduled tenant worker.

- [Studio setup and architecture](web/README.md)
- [Multi-tenant Supabase schema](supabase/saas_schema.sql)

The Studio migration must be applied to a dedicated ReelsPilot Supabase project. Do not apply it to the ImportProfit `AGENT` project. Deployment is intentionally separate.

## Important: use your own accounts

1. Fork this repository into your own GitHub account.
2. Configure your own API credentials as GitHub Actions secrets in your fork.
3. Run workflows from your fork only.

Viewing this repository or forking it does not give the maintainer access to your Instagram account, and running your own fork will not publish to the maintainer's account unless you deliberately configure their credentials. Never ask anyone to share their tokens or API keys.

## What it does

- Educational topic research and source lookup
- Short English script generation
- Photorealistic scene generation with sketch annotations and motion graphics
- Text-to-speech narration, subtitles and background music
- FFmpeg video assembly
- Supabase queue and private video storage
- Instagram Reel publishing and post-publication verification
- YouTube Shorts publishing
- Scheduled GitHub Actions runs

## Schedule

The included workflow is configured for 9:00 AM and 6:00 PM India Standard Time (03:30 and 12:30 UTC). You can change the schedule in `.github/workflows/daily.yml`.


## Analytics dashboard

A free, read-only Streamlit dashboard is included in `dashboard.py`. It reads the existing Supabase queue and shows publishing status and published links.

Run it locally from the repository root:

```powershell
pip install -r requirements.txt
$env:SUPABASE_URL="YOUR_SUPABASE_URL"
$env:SUPABASE_SECRET_KEY="YOUR_SUPABASE_SECRET_KEY"
streamlit run dashboard.py
```

Keep credentials private; do not commit them. The dashboard currently shows queue-derived status only. Views, reach, watch time and engagement are not available until the relevant Instagram Insights and YouTube Analytics permissions are granted and metrics are stored. It does not publish or delete videos.

## Project status

The maintainer has successfully generated and published a Reel using this pipeline. A clean setup on another account still requires external service configuration and testing. In particular, users must provide a compatible Cloudflare Worker/image endpoint; the Worker adapter is not included in this repository. Error reporting, queue recovery, token renewal, and research verification are still being improved.

A green Actions run by itself is not proof of publication. Always inspect the logs and verify the Reel on your own Instagram profile.

## Requirements and costs

The project uses GitHub Actions, Supabase, Meta's Instagram Graph API with Facebook Login, NVIDIA API, and a compatible image-generation endpoint. Provider free tiers, usage limits, account eligibility, and prices can change. Check each provider's current terms before running the automation.

Use only music and other assets that you have permission to publish. The repository currently has no explicit open-source licence; do not assume redistribution or commercial use is permitted until the owner adds a licence.

## Security

- Never commit API keys, tokens, Supabase server keys, or private account data.
- Store credentials only in your own fork's GitHub Actions secrets.
- Do not weaken GitHub's protection that withholds secrets from fork pull-request workflows.
- Give repository write access only to trusted collaborators.

See the [setup guide](docs/SETUP_GUIDE.md) for detailed security and troubleshooting instructions.

## Contributing

Contributions are welcome. Fork the project, test changes without exposing credentials, and open a pull request. Do not include secrets, signed URLs, private videos, or personal account data.
