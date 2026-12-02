
import os
import logging
import requests

API_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
BASE_URL = f"https://graph.instagram.com/{API_VERSION}"

logger = logging.getLogger(__name__)


def verify_published_reel(media_id):
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN")

    if not token or not media_id:
        raise RuntimeError("Instagram token or media ID missing.")

    response = requests.get(
        f"{BASE_URL}/{media_id}",
        params={
            "fields": "id,media_type,permalink,timestamp",
            "access_token": token,
        },
        timeout=30,
    )

    response.raise_for_status()
    data = response.json()

    if not all(data.get(field) for field in (
        "id", "permalink", "timestamp"
    )):
        logger.error("Instagram publication verification incomplete: %s", data)
        return False, data

    logger.info("Instagram publication verified: %s", media_id)
    return True, data


if __name__ == "__main__":
    print("Instagram Status Checker module ready.")
