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
    title = re.sub(r"\\s+", " ", str(script.get("title") or topic["topic"])).strip()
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
    description = "\\n\\n".join(part for part in description_parts if part)

    return title, description[:5000], tags


def generate_daily_reel():
    db = get_database()
    now = datetime.now(IST)
    today = now.date().isoformat()
    slot = get_time_slot()
    reel_id = f"reel_{now.strftime('%Y%m%d')}_{slot}"
    filename = f"{reel_id}.mp4"

    existing = (
        db.table("reelspilot_queue")
        .select("id")
        .eq("id", reel_id)
        .execute()
    )
    if existing.data:
        logger.info("This Reel already exists. Skipping generation.")
        return

    if not os.getenv("NVIDIA_API_KEY"):
        raise RuntimeError("NVIDIA_API_KEY is missing.")
    if not list(Path("music").glob("*.mp3")):
        raise RuntimeError("No MP3 music found in the music folder.")

    uploaded = False
    try:
        topic = run_daily_content()
        script = generate_video_script(topic)
        youtube_title, youtube_description, youtube_tags = build_youtube_metadata(script, topic)

        logger.info("Creating Reel: %s", topic["topic"])
        video_path = Path(assemble_reel(script))
        if not video_path.exists():
            raise RuntimeError("Video assembly produced no file.")

        storage = db.storage.from_(BUCKET)
        storage.upload(
            filename,
            video_path.read_bytes(),
            file_options={
                "content-type": "video/mp4",
                "upsert": "true"
            }
        )
        uploaded = True

        caption = (
            f"{script.get('title', topic['topic'])}\\n\\n"
            f"{topic['hook']}\\n\\n"
            f"Source: {script.get('source_note', topic.get('source_title', ''))}\\n"
            f"{script.get('source_url') or topic.get('source_url') or ''}\\n\\n"
            "#LearnSomethingNew #Psychology #BookSummary "
            "#PersonalGrowth #Knowledge"
        )

        db.table("reelspilot_queue").insert({
            "id": reel_id,
            "video_filename": filename,
            "caption": caption,
            "youtube_title": youtube_title,
            "youtube_description": youtube_description,
            "youtube_tags": youtube_tags,
            "youtube_status": "pending",
            "youtube_attempts": 0,
            "scheduled_date": today,
            "status": "pending",
            "attempts": 0,
            "storage_path": filename,
            "public_url": "",
            "deleted_from_storage": False
        }).execute()

        logger.info(
            "%s Reel successfully generated and queued: %s",
            slot.capitalize(),
            reel_id
        )

    except Exception:
        if uploaded:
            try:
                db.storage.from_(BUCKET).remove([filename])
            except Exception:
                logger.exception("Could not remove orphaned upload.")
        raise

    finally:
        shutil.rmtree("generated_scenes", ignore_errors=True)


if __name__ == "__main__":
    generate_daily_reel()
