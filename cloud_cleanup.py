import logging
from database import get_database

logger = logging.getLogger(__name__)

BUCKET_NAME = "reels-queue"


def delete_published_video(filename, reel):
    # Safety: only delete verified published Reels.
    if reel.get("status") != "published":
        raise RuntimeError("Cleanup blocked: Reel is not marked published.")

    if not reel.get("instagram_media_id"):
        raise RuntimeError("Cleanup blocked: Instagram media ID missing.")

    if reel.get("deleted_from_storage"):
        logger.info("Video already deleted: %s", filename)
        return True

    if not filename or "/" in filename or "\\" in filename:
        raise ValueError("Invalid storage filename.")

    db = get_database()

    logger.info("Deleting published video from storage: %s", filename)

    response = db.storage.from_(BUCKET_NAME).remove([filename])

    if response is None:
        raise RuntimeError("Storage deletion returned no response.")

    logger.info("Cloud video deleted successfully.")
    return True
