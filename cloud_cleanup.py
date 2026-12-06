import logging
from database import get_database

logger = logging.getLogger(__name__)

BUCKET_NAME = "reels-queue"


def delete_published_video(filename, reel):
    if reel.get("status") != "published":
        raise RuntimeError("Cleanup blocked: Instagram publication is not confirmed.")

    if not reel.get("instagram_media_id"):
        raise RuntimeError("Cleanup blocked: Instagram media ID missing.")

    if reel.get("youtube_status") != "published":
        raise RuntimeError("Cleanup blocked: YouTube publication is not confirmed.")

    if not reel.get("youtube_video_id"):
        raise RuntimeError("Cleanup blocked: YouTube video ID missing.")

    if reel.get("deleted_from_storage"):
        logger.info("Video already deleted: %s", filename)
        return True

    parts = filename.split("/") if isinstance(filename, str) else []
    if not parts or any(part in ("", ".", "..") for part in parts) or chr(92) in filename:
        raise ValueError("Invalid storage path.")
    tenant_id = __import__("os").getenv("REELSPILOT_USER_ID", "").strip()
    if tenant_id and (len(parts) != 2 or parts[0] != tenant_id):
        raise ValueError("Cleanup blocked: video path belongs to another workspace.")
    if not tenant_id and len(parts) != 1:
        raise ValueError("Legacy cleanup cannot access tenant video paths.")

    db = get_database()
    logger.info("Deleting video after both platform uploads: %s", filename)
    response = db.storage.from_(BUCKET_NAME).remove([filename])

    if response is None:
        raise RuntimeError("Storage deletion returned no response.")

    if not isinstance(response, list):
        raise RuntimeError("Storage deletion returned an unexpected response.")

    deleted_names = {
        str(item.get("name") or item.get("path") or "")
        for item in response
        if isinstance(item, dict)
    }
    if filename not in deleted_names:
        raise RuntimeError(
            "Supabase did not confirm deletion of the requested video."
        )

    logger.info("Cloud video deletion confirmed for %s.", filename)
    return True
