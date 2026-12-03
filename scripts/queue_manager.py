
import os
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from database import get_all_reels, update_reel
from cloud_uploader import get_video_url
from reel_validator import validate_reel
from instagram_publisher import publish_video
from instagram_status import verify_published_reel
from cloud_cleanup import delete_published_video
from run_report import save_report

IST = ZoneInfo("Asia/Kolkata")
MAX_ATTEMPTS = 3

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def safe_report(reel_id, status, attempts, error=None):
    try:
        save_report(reel_id, status, attempts, error)
    except Exception:
        logging.exception(
            "Report saving failed for %s.", reel_id
        )


def find_due_reel(reels):
    now = datetime.now(IST)
    today = now.date().isoformat()

    schedule = os.getenv("SCHEDULE_CRON", "").strip()

    if schedule == "30 3 * * *":
        slot = "morning"

    elif schedule == "30 12 * * *":
        slot = "evening"

    else:
        # Manual workflow runs use the same time boundary
        # as the video generator.
        slot = "morning" if (
            now.hour < 13 or
            (now.hour == 13 and now.minute < 30)
        ) else "evening"

    expected_id = f"reel_{now.strftime('%Y%m%d')}_{slot}"

    logging.info("Looking for today's %s Reel.", slot)

    for reel in reels:

        if reel.get("id") != expected_id:
            continue

        if reel.get("status") != "pending":
            logging.info(
                "Reel %s is not pending. Skipping.",
                expected_id
            )
            return None

        scheduled_date = str(
            reel.get("scheduled_date") or ""
        )

        if scheduled_date != today:
            continue

        attempts = int(reel.get("attempts") or 0)

        if attempts >= MAX_ATTEMPTS:
            update_reel(expected_id, {
                "status": "failed",
                "error": "Maximum attempts reached"
            })

            logging.warning(
                "Reel %s reached maximum attempts.",
                expected_id
            )
            return None

        return reel

    logging.info("No pending %s Reel found.", slot)
    return None


def process_reel(reel):
    reel_id = reel["id"]
    attempts = int(reel.get("attempts") or 0) + 1

    publish_started = False
    published_confirmed = False

    update_reel(reel_id, {
        "attempts": attempts,
        "last_attempt": datetime.now(IST).date().isoformat(),
        "error": None
    })

    try:
        # 1. Get a temporary signed URL.
        video_url = get_video_url(
            reel["video_filename"]
        )

        # 2. Validate the video.
        valid, message = validate_reel(video_url)

        if not valid:
            raise RuntimeError(
                f"Video validation failed: {message}"
            )

        update_reel(reel_id, {
            "public_url": video_url,
            "status": "publishing",
            "error": None
        })

        safe_report(reel_id, "publishing", attempts)

        # 3. Publish to Instagram.
        publish_started = True

        result = publish_video(
            video_url,
            reel.get("caption", "")
        )

        media_id = result.get("instagram_media_id")

        if not media_id:
            raise RuntimeError(
                "Instagram returned no media ID."
            )

        # 4. Verify publication.
        verified, details = verify_published_reel(
            media_id
        )

        if not verified:
            raise RuntimeError(
                "Instagram publication verification failed."
            )

        # 5. Save confirmed publication.
        update_reel(reel_id, {
            "instagram_media_id": media_id,
            "published_at": details.get("timestamp"),
            "permalink": details.get("permalink"),
            "status": "published",
            "error": None
        })

        published_confirmed = True

        # Update in-memory record for cleanup safety checks.
        reel["status"] = "published"
        reel["instagram_media_id"] = media_id
        reel["deleted_from_storage"] = False

        safe_report(reel_id, "published", attempts)

        logging.info(
            "Reel %s published and verified.",
            reel_id
        )

    except Exception as error:

        if published_confirmed:
            logging.exception(
                "Reel %s published, but a later operation failed.",
                reel_id
            )
            return

        if publish_started:
            # Never automatically retry an uncertain publication.
            new_status = "publish_uncertain"

        else:
            new_status = (
                "failed"
                if attempts >= MAX_ATTEMPTS
                else "pending"
            )

        try:
            update_reel(reel_id, {
                "status": new_status,
                "error": str(error)
            })

        except Exception:
            logging.exception(
                "Could not update failure status for %s.",
                reel_id
            )

        safe_report(
            reel_id,
            new_status,
            attempts,
            str(error)
        )

        logging.exception(
            "Reel %s processing failed. Status: %s",
            reel_id,
            new_status
        )

        return

    # 6. Delete cloud video ONLY after confirmed publication.
    try:
        delete_published_video(
            reel["video_filename"],
            reel
        )

        update_reel(reel_id, {
            "deleted_from_storage": True,
            "error": None
        })

        safe_report(reel_id, "cleaned", attempts)

        logging.info(
            "Cloud cleanup completed for %s.",
            reel_id
        )

    except Exception as cleanup_error:

        try:
            update_reel(reel_id, {
                "deleted_from_storage": False,
                "error": (
                    "Published successfully; cleanup failed: "
                    f"{cleanup_error}"
                )
            })

        except Exception:
            logging.exception(
                "Could not save cleanup error for %s.",
                reel_id
            )

        logging.warning(
            "Reel %s published, but cleanup failed: %s",
            reel_id,
            cleanup_error
        )


def main():
    logging.info("ReelsPilot started.")

    reels = get_all_reels()

    reel = find_due_reel(reels)

    if reel is None:
        logging.info("No Reel due for processing.")
        return

    process_reel(reel)

    logging.info("ReelsPilot finished.")


if __name__ == "__main__":
    main()
