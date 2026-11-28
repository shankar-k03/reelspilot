import logging
from datetime import date

from database import get_all_reels, update_reel
from reel_validator import validate_reel
from cloud_uploader import upload_video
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
        if reel["status"] != "pending":
            continue

        if reel["scheduled_date"] > today:
            continue

        if reel["attempts"] >= MAX_ATTEMPTS:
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
        video_path = f"videos/{reel['video_filename']}"
        valid, message = validate_reel(video_path)

        if not valid:
            raise ValueError(message)

        uploaded = upload_video(video_path, reel_id)

        update_reel(reel_id, {
            "storage_path": uploaded["storage_path"],
            "public_url": uploaded["public_url"],
            "status": "uploaded",
            "error": None
        })

        save_report(reel_id, "uploaded", attempts)

        update_reel(reel_id, {"status": "publishing"})

        published = publish_video(
            uploaded["public_url"],
            reel.get("caption", "")
        )

        media_id = published["instagram_media_id"]

        verified, details = verify_published_reel(media_id)

        if not verified:
            raise RuntimeError("Publication verification failed")

        update_reel(reel_id, {
            "instagram_media_id": media_id,
            "published_at": details.get("timestamp"),
            "permalink": details.get("permalink"),
            "status": "published",
            "error": None
        })

        save_report(reel_id, "published", attempts)

        reel["status"] = "published"
        reel["instagram_media_id"] = media_id

        delete_published_video(uploaded["storage_path"], reel)

        update_reel(reel_id, {"deleted_from_storage": True})

        save_report(reel_id, "cleaned", attempts)
        logging.info("Reel %s completed successfully.", reel_id)

    except Exception as error:
        current = next(
            (r for r in get_all_reels() if r["id"] == reel_id),
            {}
        )

        status = current.get("status", "pending")

        if status in ("publishing", "published"):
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

def main():
    logging.info("ReelsPilot started.")

    reels = get_all_reels()
    reel = find_due_reel(reels)

    if not reel:
        logging.info("No Reel due for processing.")
        return

    process_reel(reel)
    logging.info("ReelsPilot finished.")

if __name__ == "__main__":
    main()
