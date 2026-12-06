import logging
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from database import get_database
from daily_content import run_daily_content
from script_writer import generate_video_script
from reel_assembler import assemble_reel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BUCKET = "reels-queue"
IST = ZoneInfo("Asia/Kolkata")


def get_time_slot():
    schedule = os.getenv("SCHEDULE_CRON", "").strip()
    if schedule == "30 3 * * *":
        return "morning"
    if schedule == "30 12 * * *":
        return "evening"
    now = datetime.now(IST)
    return "morning" if (
        now.hour < 13 or
        (now.hour == 13 and now.minute < 30)
    ) else "evening"


def build_youtube_metadata(script, topic):
    title = re.sub(r"\s+", " ", str(script.get("title") or topic["topic"])).strip()
    title = title[:97].rstrip() + ("..." if len(title) > 100 else "")
    hook = str(topic.get("hook") or "").strip()
    lesson = str(topic.get("lesson") or "").strip()
    source_note = str(script.get("source_note") or topic.get("source_title") or "").strip()
    source_url = str(script.get("source_url") or topic.get("source_url") or "").strip()

    category = re.sub(r"[^a-zA-Z0-9 ]", "", str(topic.get("category") or "education")).lower()
    category_words = [word for word in category.split() if len(word) > 2]
    tags = list(dict.fromkeys(
        ["education", "learning", "psychology", "personal growth", "knowledge"]
        + category_words
    ))[:15]

    description_parts = [
        hook,
        lesson,
        "Watch this quick animated explainer to learn one useful idea and how to apply it.",
    ]
    if source_note:
        description_parts.append(f"Source: {source_note}")
    if source_url:
        description_parts.append(f"Reference: {source_url}")
    description_parts.append("#Shorts #LearnSomethingNew #Education")
    description = "\n\n".join(part for part in description_parts if part)

    return title, description[:5000], tags


def generate_daily_reel(user_id=None, content_job=None):
    preview_only = os.getenv("REELSPILOT_PREVIEW_ONLY", "").lower() == "true"
    db = get_database()
    now = datetime.now(IST)
    today = now.date().isoformat()
    slot = get_time_slot()
    user_id = (user_id or os.getenv("REELSPILOT_USER_ID", "")).strip() or None
    content_job = content_job or {}
    content_suffix = str(content_job.get("content_id") or "")[:8]
    suffix = f"_{content_suffix or user_id[:8]}" if user_id else ""
    reel_id = f"reel_{now.strftime('%Y%m%d')}_{slot}{suffix}"
    filename = f"{reel_id}.mp4"
    storage_path = f"{user_id}/{filename}" if user_id else filename

    if not preview_only:
        existing_query = (
            db.table("reelspilot_queue")
            .select("id")
            .eq("id", reel_id)
        )
        if user_id:
            existing_query = existing_query.eq("user_id", user_id)
        else:
            existing_query = existing_query.is_("user_id", "null")
        existing = existing_query.execute()
        if existing.data:
            logger.info("This Reel already exists. Skipping generation.")
            return

    if not os.getenv("NVIDIA_API_KEY"):
        raise RuntimeError("NVIDIA_API_KEY is missing.")
    if not list(Path("music").glob("*.mp3")):
        raise RuntimeError("No MP3 music found in the music folder.")

    uploaded = False
    try:
        topic = run_daily_content(
            user_brief=content_job.get("prompt"),
            category=content_job.get("category")
        )
        script = generate_video_script(
            topic,
            style=content_job.get("style", "cinematic"),
            language=content_job.get("language", "English")
        )
        youtube_title, youtube_description, youtube_tags = build_youtube_metadata(script, topic)
        if user_id and content_job.get("content_id"):
            db.table("reelspilot_content").update({
                "title": script.get("title") or topic["topic"],
                "status": "rendering",
                "source_data": topic,
                "script": script,
                "updated_at": datetime.now(IST).isoformat()
            }).eq("id", content_job["content_id"]).eq("user_id", user_id).execute()

        logger.info("Creating Reel: %s", topic["topic"])
        video_path = Path(assemble_reel(script))
        if not video_path.exists():
            raise RuntimeError("Video assembly produced no file.")

        if preview_only:
            preview_dir = Path("preview_output")
            preview_dir.mkdir(parents=True, exist_ok=True)
            preview_file = preview_dir / filename
            shutil.copy2(video_path, preview_file)
            logger.info("PREVIEW ONLY: saved sample video to %s; no queue or publishing changes made.", preview_file)
            return

        storage = db.storage.from_(BUCKET)
        storage.upload(
            storage_path,
            video_path.read_bytes(),
            file_options={
                "content-type": "video/mp4",
                "upsert": "true"
            }
        )
        uploaded = True

        caption = (
            f"{script.get('title', topic['topic'])}\n\n"
            f"{topic['hook']}\n\n"
            f"Source: {script.get('source_note', topic.get('source_title', ''))}\n"
            f"{script.get('source_url') or topic.get('source_url') or ''}\n\n"
            "#LearnSomethingNew #Psychology #BookSummary "
            "#PersonalGrowth #Knowledge"
        )

        db.table("reelspilot_queue").insert({
            "id": reel_id,
            "user_id": user_id,
            "content_id": content_job.get("content_id"),
            "video_filename": filename,
            "caption": caption,
            "youtube_title": youtube_title,
            "youtube_description": youtube_description,
            "youtube_tags": youtube_tags,
            "youtube_status": "review" if user_id else "pending",
            "youtube_attempts": 0,
            "scheduled_date": today,
            "status": "review" if user_id else "pending",
            "attempts": 0,
            "storage_path": storage_path,
            "public_url": "",
            "deleted_from_storage": False
        }).execute()
        if user_id and content_job.get("content_id"):
            db.table("reelspilot_content").update({
                "status": "review",
                "video_path": storage_path,
                "updated_at": datetime.now(IST).isoformat()
            }).eq("id", content_job["content_id"]).eq("user_id", user_id).execute()

        logger.info(
            "%s Reel successfully generated and queued: %s",
            slot.capitalize(),
            reel_id
        )

    except Exception:
        if uploaded:
            try:
                db.storage.from_(BUCKET).remove([storage_path])
            except Exception:
                logger.exception("Could not remove orphaned upload.")
        raise

    finally:
        shutil.rmtree("generated_scenes", ignore_errors=True)


if __name__ == "__main__":
    generate_daily_reel()
