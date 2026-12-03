import logging
import os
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
        logger.info("This Reel already exists. Skipping.")
        return

    if not os.getenv("NVIDIA_API_KEY"):
        raise RuntimeError("NVIDIA_API_KEY is missing.")

    if not list(Path("music").glob("*.mp3")):
        raise RuntimeError("No MP3 music found in the music folder.")

    uploaded = False

    try:
        # 1. Research and select an educational topic.
        topic = run_daily_content()

        # 2. Write an evidence-led educational Reel script using NVIDIA.
        script = generate_video_script(topic)

        # 3. Assemble animated explainer visuals, narration, subtitles and music.
        logger.info("Creating Reel: %s", topic["topic"])
        video_path = Path(assemble_reel(script))

        if not video_path.exists():
            raise RuntimeError("Video assembly produced no file.")

        # 4. Upload the final video to Supabase.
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

        # 5. Save the Reel in the existing publishing queue.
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
            "video_filename": filename,
            "caption": caption,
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
