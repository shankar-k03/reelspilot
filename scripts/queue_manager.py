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


def safe_report(reel_id, status, attempts, error=None):
    """Reporting errors must never interrupt publishing."""
    try:
        save_report(reel_id, status, attempts, error)
    except Exception:
        logging.exception("Report saving failed for %s.", reel_id)


def find_due_reel(reels):
    today = date.today().isoformat()

    for reel in reels:
        if reel.get("status") != "pending":
            continue

        scheduled_date = str(reel.get("scheduled_date") or "")

        # Skip reels scheduled for a future date.
        if scheduled_date > today:
            continue

        attempts = int(reel.get("attempts") or 0)

        # Stop reels that exceeded the retry limit.
        if attempts >= MAX_ATTEMPTS:
            update_reel(reel["id"], {
                "status": "failed",
                "error": "Maximum attempts reached"
            })

            logging.warning(
                "Reel %s reached maximum attempts.",
                reel["id"]
            )
            continue

        return reel

    return None


def process_reel(reel):
    reel_id = reel["id"]
    attempts = int(reel.get("attempts") or 0) + 1

    publish_started = False
    published_confirmed = False
    media_id = None

    # Record attempt.
    update_reel(reel_id, {
        "attempts": attempts,
        "last_attempt": date.today().isoformat(),
        "error": None
    })

    try:
        # 1. Retrieve video URL.
        video_url = get_video_url(reel["video_filename"])

        # 2. Validate video before contacting Instagram.
        valid, message = validate_reel(video_url)

        if not valid:
            raise RuntimeError(f"Video validation failed: {message}")

        update_reel(reel_id, {
            "public_url": video_url,
            "status": "publishing",
            "error": None
        })

        safe_report(reel_id, "publishing", attempts)

        # 3. Instagram publishing begins.
        # From this point, errors are treated as uncertain to avoid duplicates.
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

        # 4. Verify publication using Instagram.
        verified, details = verify_published_reel(media_id)

        if not verified:
            raise RuntimeError(
                "Instagram publication verification failed."
            )

        # 5. Save confirmed publication to database.
        update_reel(reel_id, {
            "instagram_media_id": media_id,
            "published_at": details.get("timestamp"),
            "permalink": details.get("permalink"),
            "status": "published",
            "error": None
        })

        published_confirmed = True

        reel["status"] = "published"
        reel["instagram_media_id"] = media_id
        reel["deleted_from_storage"] = False

        safe_report(reel_id, "published", attempts)

        logging.info(
            "Reel %s successfully published and verified.",
        reel_id
        )

    except Exception as error:

        # If publishing has started, NEVER automatically retry.
        # The Instagram post may already exist.
        if published_confirmed:
            logging.exception(
                "Reel %s was published, but a later step failed.",
                reel_id
            )
            return

        if publish_started:
            new_status = "publish_uncertain"

        else:
            # Safe to retry because publishing was never started.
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

    # 6. Cleanup ONLY after publication is verified and saved.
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

        # Publication stays published.
        # Cleanup failure must never trigger another post.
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
