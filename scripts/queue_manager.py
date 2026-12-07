import os
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from database import get_all_reels, update_reel
from cloud_uploader import get_video_url
from reel_validator import validate_reel
from instagram_publisher import (
    publish_video as publish_instagram,
    InstagramPublishUncertain,
)
from instagram_status import verify_published_reel
from youtube_publisher import publish_short, YouTubeUploadUncertain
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
        logging.exception("Report saving failed for %s.", reel_id)


def find_due_reel(reels):
    now = datetime.now(IST)
    today = now.date().isoformat()
    schedule = os.getenv("SCHEDULE_CRON", "").strip()

    if schedule == "30 3 * * *":
        slot = "morning"
    elif schedule == "30 12 * * *":
        slot = "evening"
    else:
        slot = "morning" if (
            now.hour < 13 or
            (now.hour == 13 and now.minute < 30)
        ) else "evening"

    expected_id = f"reel_{now.strftime('%Y%m%d')}_{slot}"
    logging.info("Looking for pending Reel work (today's slot: %s).", slot)

    # Process the oldest due queue item first so a missed/failed prior-day
    # Reel is not permanently stranded when the next schedule slot arrives.
    ordered_reels = sorted(
        reels,
        key=lambda item: (
            str(item.get("scheduled_date") or "9999-12-31"),
            str(item.get("id") or ""),
        ),
    )

    for reel in ordered_reels:
        scheduled_date = str(reel.get("scheduled_date") or "")
        if not scheduled_date or scheduled_date > today:
            continue

        # SaaS posts use the creator's exact scheduled timestamp (stored in UTC).
        # Legacy queue rows without a timestamp retain their date-based behaviour.
        scheduled_at = reel.get("scheduled_at")
        if scheduled_at:
            try:
                scheduled_time = datetime.fromisoformat(
                    str(scheduled_at).replace("Z", "+00:00")
                )
                if scheduled_time.tzinfo is None:
                    scheduled_time = scheduled_time.replace(tzinfo=IST)
                if scheduled_time.astimezone(IST) > now:
                    continue
            except (TypeError, ValueError):
                logging.warning("Skipping Reel %s: invalid scheduled_at value.", reel.get("id"))
                continue

        # Do not process today's later slot early, but allow overdue records.
        if scheduled_date == today and not reel.get("user_id") and reel.get("id") != expected_id:
            continue

        reel_id = reel.get("id")

        # A runner may be cancelled after marking a platform as in-flight.
        # Never blindly retry these states: the remote platform may already
        # have accepted the upload. Move them to an explicit manual-verification state.
        if reel.get("status") == "publishing":
            update_reel(reel_id, {
                "status": "publish_uncertain",
                "error": "Previous run stopped while Instagram publishing was in progress. Check Instagram before retrying."
            })
            reel["status"] = "publish_uncertain"

        if reel.get("youtube_status") == "uploading":
            update_reel(reel_id, {
                "youtube_status": "publish_uncertain",
                "youtube_error": "Previous run stopped while YouTube upload was in progress. Check YouTube Studio before retrying."
            })
            reel["youtube_status"] = "publish_uncertain"

        instagram_pending = reel.get("status") == "pending"
        youtube_pending = reel.get("youtube_status", "pending") == "pending"

        if not instagram_pending and not youtube_pending:
            continue

        if instagram_pending and int(reel.get("attempts") or 0) >= MAX_ATTEMPTS:
            update_reel(reel_id, {
                "status": "failed",
                "error": "Instagram maximum attempts reached"
            })
            reel["status"] = "failed"
            instagram_pending = False

        if youtube_pending and int(reel.get("youtube_attempts") or 0) >= MAX_ATTEMPTS:
            update_reel(reel_id, {
                "youtube_status": "failed",
                "youtube_error": "YouTube maximum attempts reached"
            })
            reel["youtube_status"] = "failed"
            youtube_pending = False

        if instagram_pending or youtube_pending:
            logging.info("Selected due Reel %s for processing.", reel_id)
            return reel

    logging.info("No pending Reel is due for processing.")
    return None


def process_reel(reel):
    reel_id = reel["id"]
    filename = reel["video_filename"]
    storage_path = reel.get("storage_path") or filename
    instagram_pending = reel.get("status") == "pending"
    youtube_pending = reel.get("youtube_status", "pending") == "pending"

    try:
        video_url = get_video_url(filename, storage_path=storage_path)
        valid, message = validate_reel(video_url)
        if not valid:
            raise RuntimeError(f"Video validation failed: {message}")

        update_reel(reel_id, {"public_url": video_url})

    except Exception as error:
        logging.exception("Could not prepare video %s.", reel_id)
        updates = {}
        if instagram_pending:
            attempts = int(reel.get("attempts") or 0) + 1
            updates.update({
                "attempts": attempts,
                "status": "failed" if attempts >= MAX_ATTEMPTS else "pending",
                "error": f"Video preparation failed: {error}"
            })
            reel["attempts"] = attempts
            reel["status"] = updates["status"]
            safe_report(reel_id, updates["status"], attempts, str(error))
        if youtube_pending:
            attempts = int(reel.get("youtube_attempts") or 0) + 1
            updates.update({
                "youtube_attempts": attempts,
                "youtube_status": "failed" if attempts >= MAX_ATTEMPTS else "pending",
                "youtube_error": f"Video preparation failed: {error}"
            })
            reel["youtube_attempts"] = attempts
            reel["youtube_status"] = updates["youtube_status"]
        if updates:
            update_reel(reel_id, updates)
        return

    # Instagram and YouTube are attempted independently.
    if instagram_pending:
        attempts = int(reel.get("attempts") or 0) + 1
        update_reel(reel_id, {
            "attempts": attempts,
            "last_attempt": datetime.now(IST).date().isoformat(),
            "status": "publishing",
            "error": None
        })
        safe_report(reel_id, "publishing", attempts)

        media_id = None
        try:
            result = publish_instagram(video_url, reel.get("caption", ""))
            media_id = result.get("instagram_media_id")
            if not media_id:
                raise RuntimeError("Instagram returned no media ID.")

            update_reel(reel_id, {"instagram_media_id": media_id})
            reel["instagram_media_id"] = media_id
            try:
                verified, details = verify_published_reel(media_id)
            except Exception as verification_error:
                raise InstagramPublishUncertain(
                    f"Instagram media ID {media_id} was returned, but verification failed: {verification_error}"
                ) from verification_error
            if not verified:
                raise InstagramPublishUncertain(
                    "Instagram returned a media ID, but publication verification is incomplete."
                )

            update_reel(reel_id, {
                "instagram_media_id": media_id,
                "published_at": details.get("timestamp"),
                "permalink": details.get("permalink"),
                "status": "published",
                "error": None
            })
            reel["status"] = "published"
            reel["instagram_media_id"] = media_id
            safe_report(reel_id, "published", attempts)
            logging.info("Instagram publication confirmed for %s.", reel_id)

        except InstagramPublishUncertain as error:
            update_reel(reel_id, {
                "status": "publish_uncertain",
                "error": str(error)
            })
            reel["status"] = "publish_uncertain"
            logging.exception("Instagram outcome is uncertain for %s: %s", reel_id, error)
        except Exception as error:
            new_status = "failed" if attempts >= MAX_ATTEMPTS else "pending"
            update_reel(reel_id, {
                "status": new_status,
                "error": str(error)
            })
            reel["status"] = new_status
            logging.exception("Instagram failed for %s: %s", reel_id, error)

    if youtube_pending:
        attempts = int(reel.get("youtube_attempts") or 0) + 1
        update_reel(reel_id, {
            "youtube_attempts": attempts,
            "youtube_error": None,
            "youtube_status": "uploading"
        })

        upload_started = False
        try:
            upload_started = True
            result = publish_short(
                video_url=video_url,
                title=reel.get("youtube_title") or reel.get("caption", "")[:100],
                description=reel.get("youtube_description") or reel.get("caption", ""),
                tags=reel.get("youtube_tags") or [],
            )
            video_id = result.get("youtube_video_id")
            if not video_id:
                raise RuntimeError("YouTube returned no video ID.")

            update_reel(reel_id, {
                "youtube_video_id": video_id,
                "youtube_url": result.get("youtube_url"),
                "youtube_status": "published",
                "youtube_published_at": datetime.now(IST).isoformat(),
                "youtube_error": None
            })
            reel["youtube_status"] = "published"
            reel["youtube_video_id"] = video_id
            logging.info("YouTube publication confirmed: %s", video_id)

        except YouTubeUploadUncertain as error:
            new_status = "publish_uncertain"
            update_reel(reel_id, {
                "youtube_status": new_status,
                "youtube_error": str(error)
            })
            reel["youtube_status"] = new_status
            logging.exception("YouTube outcome is uncertain for %s: %s", reel_id, error)
        except Exception as error:
            new_status = "failed" if attempts >= MAX_ATTEMPTS else "pending"
            update_reel(reel_id, {
                "youtube_status": new_status,
                "youtube_error": str(error)
            })
            reel["youtube_status"] = new_status
            logging.exception("YouTube failed for %s: %s", reel_id, error)

    # Keep the source video until BOTH platforms are confirmed published.
    latest = reel
    if (
        latest.get("status") == "published"
        and latest.get("youtube_status") == "published"
        and not latest.get("deleted_from_storage")
    ):
        try:
            deleted = delete_published_video(storage_path, latest)
            if deleted is not True:
                raise RuntimeError("Supabase did not confirm successful storage deletion.")
            update_reel(reel_id, {
                "deleted_from_storage": True,
                "error": None
            })
            safe_report(reel_id, "cleaned", int(latest.get("attempts") or 0))
            logging.info("Both platforms published; cloud video cleaned up.")
        except Exception as error:
            update_reel(reel_id, {
                "deleted_from_storage": False,
                "error": f"Both platforms published; cleanup failed: {error}"
            })
            logging.warning("Cloud cleanup failed for %s: %s", reel_id, error)
    else:
        logging.info(
            "Retaining cloud video. Instagram=%s, YouTube=%s",
            latest.get("status"),
            latest.get("youtube_status")
        )


def cleanup_old_published_videos(reels):
    """Remove old cloud files only when both platform publications are verified."""
    cleaned = 0
    for reel in reels:
        if (
            reel.get("status") != "published"
            or not reel.get("instagram_media_id")
            or reel.get("youtube_status") != "published"
            or not reel.get("youtube_video_id")
            or reel.get("deleted_from_storage")
        ):
            continue

        filename = reel.get("storage_path") or reel.get("video_filename")
        try:
            deleted = delete_published_video(filename, reel)
            if deleted is not True:
                raise RuntimeError("Supabase did not confirm successful storage deletion.")
            update_reel(reel["id"], {
                "deleted_from_storage": True,
                "error": None
            })
            safe_report(reel["id"], "cleaned", int(reel.get("attempts") or 0))
            reel["deleted_from_storage"] = True
            cleaned += 1
            logging.info("Historical cloud video cleaned: %s", reel["id"])
        except Exception as error:
            logging.warning(
                "Historical cleanup skipped for %s: %s",
                reel.get("id"), error
            )

    logging.info("Historical cleanup completed; deleted %s eligible file(s).", cleaned)


def main():
    logging.info("ReelsPilot dual-platform publisher started.")
    reels = get_all_reels()
    cleanup_old_published_videos(reels)
    reel = find_due_reel(reels)
    if reel is None:
        logging.info("No Reel due for processing.")
        return
    process_reel(reel)
    logging.info("ReelsPilot finished.")


if __name__ == "__main__":
    main()
