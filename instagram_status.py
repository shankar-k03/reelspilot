
import os
import logging
import requests

API_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
BASE_URL = f"https://graph.facebook.com/{API_VERSION}"

logger = logging.getLogger(__name__)


def verify_published_reel(media_id):
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()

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

    try:
        data = response.json()
    except ValueError:
        raise RuntimeError(
            f"Invalid Instagram API response: {response.text[:500]}"
        )

    if not response.ok:
        error = data.get("error", {})
        raise RuntimeError(
            f"Publication verification failed: "
            f"HTTP {response.status_code} | "
            f"{error.get('message', data)}"
        )

    if not all(data.get(field) for field in (
        "id", "permalink", "timestamp"
    )):
        logger.error(
            "Publication verification incomplete: %s", data
        )
        return False, data

    logger.info("Instagram publication verified: %s", media_id)

    return True, data


if __name__ == "__main__":
    print("Instagram Status Checker module ready.")
