"""Scheduled multi-tenant worker for ReelsPilot Studio.

Runs from GitHub Actions. It claims creator jobs, generates review-ready videos,
then publishes only queue rows explicitly approved by their owner.
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
from supabase import create_client

from ai_video_generator import generate_daily_reel
from database import get_all_reels
from analytics_collector import collect_all
from scripts.queue_manager import (
    cleanup_old_published_videos,
    find_due_reel,
    process_reel,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger("reelspilot.saas_worker")


def database():
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not url or not key:
        raise RuntimeError("SUPABASE_URL and SUPABASE_SECRET_KEY are required.")
    return create_client(url, key)


def decrypt(value):
    if not value:
        return None
    key = os.getenv("OAUTH_ENCRYPTION_KEY", "").strip()
    if not key:
        raise RuntimeError("OAUTH_ENCRYPTION_KEY is required to read connected channels.")
    return Fernet(key.encode()).decrypt(value.encode()).decode()


def load_user_connections(db, user_id):
    rows = db.table("reelspilot_connections").select(
        "provider,external_account_id,account_name,access_token_ciphertext,refresh_token_ciphertext,token_expires_at,metadata"
    ).eq("user_id", user_id).execute().data or []
    return {row["provider"]: row for row in rows}


def configure_tenant(user_id, connections):
    os.environ["REELSPILOT_USER_ID"] = user_id
    instagram = connections.get("instagram")
    youtube = connections.get("youtube")
    os.environ["INSTAGRAM_ACCESS_TOKEN"] = decrypt(instagram.get("access_token_ciphertext")) if instagram else ""
    os.environ["INSTAGRAM_USER_ID"] = instagram.get("external_account_id", "") if instagram else ""
    os.environ["YOUTUBE_REFRESH_TOKEN"] = decrypt(youtube.get("refresh_token_ciphertext")) if youtube else ""
    os.environ["YOUTUBE_CLIENT_ID"] = os.getenv("YOUTUBE_CLIENT_ID", "")
    os.environ["YOUTUBE_CLIENT_SECRET"] = os.getenv("YOUTUBE_CLIENT_SECRET", "")
    os.environ["INSTAGRAM_APP_ID"] = os.getenv("INSTAGRAM_APP_ID", "")
    os.environ["INSTAGRAM_APP_SECRET"] = os.getenv("INSTAGRAM_APP_SECRET", "")
    return bool(instagram and os.environ["INSTAGRAM_ACCESS_TOKEN"]), bool(youtube and os.environ["YOUTUBE_REFRESH_TOKEN"])


def enqueue_autopilot_jobs(db):
    """Queue one video ahead of each configured local publishing slot."""
    now = datetime.now(timezone.utc)
    profiles = db.table("reelspilot_profiles").select(
        "user_id,autopilot_topic,autopilot_category,autopilot_daily_video_count,"
        "autopilot_publish_times,autopilot_timezone,autopilot_last_slot,"
        "autopilot_auto_publish,language,tone"
    ).eq("autopilot_enabled", True).execute().data or []
    for profile in profiles:
        user_id = profile.get("user_id")
        topic = (profile.get("autopilot_topic") or "").strip()
        if not user_id or not topic:
            continue
        active = db.table("reelspilot_jobs").select("id").eq(
            "user_id", user_id
        ).eq("job_type", "generate").in_("status", ["queued", "running"]).limit(1).execute().data or []
        if active:
            continue

        try:
            zone = ZoneInfo(profile.get("autopilot_timezone") or "Asia/Kolkata")
        except Exception:
            log.exception("Invalid Autopilot timezone for workspace %s", user_id[:8])
            continue
        local_now = now.astimezone(zone)
        daily_count = int(profile.get("autopilot_daily_video_count") or 2)
        configured_times = profile.get("autopilot_publish_times") or []
        automatic_times = {1: ["18:00"], 2: ["09:00", "18:00"], 3: ["09:00", "14:00", "19:00"], 4: ["08:00", "12:00", "16:00", "20:00"], 5: ["08:00", "11:00", "14:00", "17:00", "20:00"]}
        times = sorted(set(configured_times if configured_times else automatic_times.get(daily_count, automatic_times[2])))
        if len(times) != daily_count or not times:
            log.warning("Autopilot schedule is invalid for workspace %s.", user_id[:8])
            continue

        # Start generation up to 60 minutes before the requested publish time.
        # The content row carries scheduled_at so the publisher waits for that slot.
        eligible = []
        for time_value in times:
            try:
                hour, minute = map(int, time_value.split(":"))
                slot_local = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                slot_utc = slot_local.astimezone(timezone.utc)
                if local_now >= slot_local - timedelta(minutes=60) and local_now <= slot_local + timedelta(minutes=60):
                    slot_key = f"{local_now.date().isoformat()}T{time_value}"
                    if slot_key != profile.get("autopilot_last_slot"):
                        eligible.append((slot_local, slot_utc, slot_key))
            except (ValueError, TypeError):
                log.warning("Invalid Autopilot time '%s' for workspace %s.", time_value, user_id[:8])
                continue
        if not eligible:
            continue
        slot_local, slot_utc, slot_key = sorted(eligible, key=lambda item: item[0])[0]

        local_day_start = local_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
        todays_content = db.table("reelspilot_content").select(
            "id,prompt,created_at"
        ).eq("user_id", user_id).gte("created_at", local_day_start).execute().data or []
        autopilot_count = sum(
            1 for item in todays_content
            if str(item.get("prompt") or "").startswith("AUTOPILOT::")
        )
        if autopilot_count >= daily_count:
            log.info("Autopilot daily limit reached for workspace %s.", user_id[:8])
            continue

        prompt = (
            "AUTOPILOT:: Create one fresh, original short-form educational video idea strictly within this fixed niche: "
            + topic
            + ". Research a specific, interesting angle suitable for a 30-60 second vertical video. "
            "Avoid repeating the topics and titles in the creator's recent video library. "
            "Use accurate, responsibly phrased facts, a strong opening hook, clear explanation and memorable ending. "
            "Do not drift into unrelated niches. Topic brief: " + topic
        )
        category = profile.get("autopilot_category") or "psychology"
        language = profile.get("language") or "English"
        style = profile.get("tone") or "cinematic"
        content = db.table("reelspilot_content").insert({
            "user_id": user_id,
            "title": "Autopilot · " + topic[:80],
            "prompt": prompt,
            "category": category,
            "style": style,
            "language": language,
            "status": "queued",
            "scheduled_at": slot_utc.isoformat(),
            "source_data": {
                "source": "autopilot",
                "niche": topic,
                "scheduled_slot": slot_key,
                "timezone": profile.get("autopilot_timezone") or "UTC",
            },
        }).execute().data[0]
        db.table("reelspilot_jobs").insert({
            "user_id": user_id,
            "content_id": content["id"],
            "job_type": "generate",
            "status": "queued",
            "payload": {
                "prompt": prompt,
                "category": category,
                "style": style,
                "language": language,
                "autopilot": True,
            },
            "run_after": now.isoformat(),
        }).execute()
        db.table("reelspilot_profiles").update({
            "autopilot_last_slot": slot_key,
        }).eq("user_id", user_id).execute()
        log.info(
            "Autopilot queued video for workspace %s at %s (%s).",
            user_id[:8], slot_local.strftime("%Y-%m-%d %H:%M"), profile.get("autopilot_timezone")
        )


def process_generation_jobs(db):
    stale_before = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    exhausted = db.table("reelspilot_jobs").select(
        "id,user_id,content_id"
    ).eq("job_type", "generate").eq("status", "running").lt(
        "updated_at", stale_before
    ).gte("attempts", 3).execute().data or []
    for stale_job in exhausted:
        db.table("reelspilot_content").update({
            "status": "failed",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }).eq("id", stale_job["content_id"]).eq("user_id", stale_job["user_id"]).execute()
        db.table("reelspilot_jobs").update({
            "status": "failed",
            "error": "Stopped after three interrupted attempts.",
            "updated_at": datetime.now(timezone.utc).isoformat()
        }).eq("id", stale_job["id"]).eq("user_id", stale_job["user_id"]).execute()
    db.table("reelspilot_jobs").update({
        "status": "queued",
        "error": "Recovered after an interrupted worker run.",
        "updated_at": datetime.now(timezone.utc).isoformat()
    }).eq("job_type", "generate").eq("status", "running").lt("updated_at", stale_before).lt("attempts", 3).execute()
    jobs = db.table("reelspilot_jobs").select(
        "id,user_id,content_id,payload,attempts"
    ).eq("job_type", "generate").eq("status", "queued").lte(
        "run_after", datetime.now(timezone.utc).isoformat()
    ).order("created_at").limit(2).execute().data or []
    for job in jobs:
        job_id = job["id"]
        user_id = job["user_id"]
        payload = job.get("payload") or {}
        content_id = job.get("content_id")
        log.info("Starting generation job %s for workspace %s", job_id, user_id[:8])
        # Claim the job atomically. A plain SELECT followed by UPDATE lets
        # two overlapping workers generate and publish the same content.
        claim_result = db.rpc("reelspilot_claim_generation_job", {
            "p_job_id": job_id,
            "p_user_id": user_id,
        }).execute()
        claimed_rows = getattr(claim_result, "data", None) or []
        if not claimed_rows:
            log.info("Generation job %s was claimed by another worker; skipping.", job_id)
            continue
        try:
            configure_tenant(user_id, {})
            profile = db.table("reelspilot_profiles").select(
                "niche,language,tone,approval_required,autopilot_auto_publish"
            ).eq("user_id", user_id).maybe_single().execute().data or {}
            creator_brief = str(payload.get("prompt") or "").strip()
            if profile.get("niche"):
                creator_brief += "\nCreator's channel niche: " + profile["niche"]
            generate_daily_reel(user_id=user_id, content_job={
                **payload,
                "prompt": creator_brief,
                "content_id": content_id,
                "style": payload.get("style") or profile.get("tone") or "cinematic",
                "language": payload.get("language") or profile.get("language") or "English",
            })
            approval_required = profile.get("approval_required", True)
            if payload.get("autopilot"):
                approval_required = not bool(profile.get("autopilot_auto_publish", False))
            if not approval_required:
                db.table("reelspilot_queue").update({
                    "status": "pending", "youtube_status": "pending"
                }).eq("content_id", content_id).eq("user_id", user_id).execute()
            db.table("reelspilot_content").update({
                "status": "review" if approval_required else "approved",
                "updated_at": datetime.now(timezone.utc).isoformat()
            }).eq("id", content_id).eq("user_id", user_id).execute()
            db.table("reelspilot_jobs").update({
                "status": "succeeded", "error": None,
                "updated_at": datetime.now(timezone.utc).isoformat()
            }).eq("id", job_id).eq("user_id", user_id).execute()
            log.info("Generation job %s completed; approval_required=%s.", job_id, approval_required)
        except Exception as exc:
            log.exception("Generation job %s failed.", job_id)
            db.table("reelspilot_content").update({
                "status": "failed", "updated_at": datetime.now(timezone.utc).isoformat()
            }).eq("id", content_id).eq("user_id", user_id).execute()
            db.table("reelspilot_jobs").update({
                "status": "failed", "error": str(exc)[:1500],
                "updated_at": datetime.now(timezone.utc).isoformat()
            }).eq("id", job_id).eq("user_id", user_id).execute()


def process_approved_queue(db):
    rows = db.table("reelspilot_queue").select("user_id").not_.is_(
        "user_id", "null"
    ).execute().data or []
    tenant_ids = sorted({row["user_id"] for row in rows if row.get("user_id")})
    for user_id in tenant_ids:
        connections = load_user_connections(db, user_id)
        has_instagram, has_youtube = configure_tenant(user_id, connections)
        if not has_instagram:
            db.table("reelspilot_queue").update({
                "status": "not_connected",
                "error": "Connect an Instagram Professional account to publish this platform."
            }).eq("user_id", user_id).eq("status", "pending").execute()
        if not has_youtube:
            db.table("reelspilot_queue").update({
                "youtube_status": "not_connected",
                "youtube_error": "Connect a YouTube channel to publish this platform."
            }).eq("user_id", user_id).eq("youtube_status", "pending").execute()

        reels = get_all_reels()
        cleanup_old_published_videos(reels)
        # Process all due approved items for this user in one scheduled run.
        for _ in range(2):
            reels = get_all_reels()
            # The content table is the source of truth for each creator's
            # requested publishing time; merge it into the queue records.
            content_ids = list({r.get("content_id") for r in reels if r.get("content_id")})
            schedule_by_content = {}
            if content_ids:
                scheduled_content = db.table("reelspilot_content").select(
                    "id,scheduled_at"
                ).eq("user_id", user_id).in_("id", content_ids).execute().data or []
                schedule_by_content = {
                    row["id"]: row.get("scheduled_at") for row in scheduled_content
                }
            for row in reels:
                if row.get("content_id"):
                    row["scheduled_at"] = schedule_by_content.get(row["content_id"])
            reel = find_due_reel(reels)
            if reel is None:
                break
            process_reel(reel)
            latest = db.table("reelspilot_queue").select(
                "status,youtube_status,content_id"
            ).eq("id", reel["id"]).eq("user_id", user_id).maybe_single().execute().data
            if latest and latest.get("content_id") and (
                latest.get("status") == "published" or latest.get("youtube_status") == "published"
            ):
                db.table("reelspilot_content").update({
                    "status": "published",
                    "updated_at": datetime.now(timezone.utc).isoformat()
                }).eq("id", latest["content_id"]).eq("user_id", user_id).execute()
        try:
            collect_all()
        except Exception:
            log.exception("Analytics collection failed for workspace %s.", user_id[:8])


def main():
    db = database()
    enqueue_autopilot_jobs(db)
    process_generation_jobs(db)
    process_approved_queue(db)
    log.info("ReelsPilot multi-tenant worker finished.")


if __name__ == "__main__":
    main()
