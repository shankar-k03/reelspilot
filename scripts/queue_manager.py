
import logging
from datetime import date

from database import get_all_reels, update_reel
from cloud_uploader import get_video_url
from reel_validator import validate_reel
from instagram_publisher import publish_video
from instagram_status import verify_published_reel
from cloud_cleanup import delete_published_video
from run_report import save_report

MAX_ATTEMPTS = 3

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)


def find_due_reel(reels):
    today = date.today().isoformat()

    for reel in reels:
        if reel.get("status") != "pending":
            continue

        if str(reel.get("scheduled_date", "")) > today:
            continue

        if reel.get("attempts", 0) >= MAX_ATTEMPTS:
            update_reel(reel["id"], {
                "status": "failed",
                "error": "Maximum attempts reached"
            })
            continue

        return reel

    return None


def process_reel(reel):
    reel_id = reel["id"]
    attempts = reel.get("attempts", 0) + 1

    update_reel(reel_id, {
        "attempts": attempts,
        "last_attempt": date.today().isoformat()
    })

    try:
        video_url = get_video_url(reel["video_filename"])

        valid, message = validate_reel(video_url)
        if not valid:
            raise RuntimeError(message)

        update_reel(reel_id, {
            "public_url": video_url,
            "status": "publishing",
            "error": None
        })

        save_report(reel_id, "publishing", attempts)

        result = publish_video(video_url, reel.get("caption", ""))
        media_id = result["instagram_media_id"]

        verified, details = verify_published_reel(media_id)

        if not verified:
            raise RuntimeError("Instagram publication verification failed.")

        update_reel(reel_id, {
            "instagram_media_id": media_id,
            "published_at": details.get("timestamp"),
            "permalink": details.get("permalink"),
            "status": "published",
            "error": None
        })

        reel["status"] = "published"
        reel["instagram_media_id"] = media_id

        save_report(reel_id, "published", attempts)

        logging.info("Reel %s successfully published and verified.", reel_id)

    except Exception as error:
        current = next(
            (item for item in get_all_reels() if item["id"] == reel_id),
            {}
        )

        current_status = current.get("status", "pending")

        if current_status in ("publishing", "publish_uncertain", "published"):
            new_status = "publish_uncertain"
        elif attempts >= MAX_ATTEMPTS:
            new_status = "failed"
        else:
            new_status = "pending"

        update_reel(reel_id, {
            "status": new_status,
            "error": str(error)
        })

        save_report(reel_id, new_status, attempts, str(error))
        logging.exception("Reel processing failed.")
        return

    # Cleanup is separate. A cleanup failure must NOT undo publication.
    try:
        delete_published_video(reel["video_filename"], reel)

        update_reel(reel_id, {
            "deleted_from_storage": True
        })

        save_report(reel_id, "cleaned", attempts)
        logging.info("Cloud cleanup completed for %s.", reel_id)

    except Exception as cleanup_error:
        update_reel(reel_id, {
            "deleted_from_storage": False,
            "error": f"Published successfully; cleanup failed: {cleanup_error}"
        })

        logging.warning(
            "Reel %s published successfully, but cloud cleanup failed: %s",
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
