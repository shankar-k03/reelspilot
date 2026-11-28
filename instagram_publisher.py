
import os
import time
import logging
import requests

API_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
BASE_URL = f"https://graph.instagram.com/{API_VERSION}"

logger = logging.getLogger(__name__)


def get_credentials():
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN")
    user_id = os.getenv("INSTAGRAM_USER_ID")

    if not token or not user_id:
        raise RuntimeError("Instagram credentials are missing.")

    return token, user_id


def create_reel_container(video_url, caption):
    token, user_id = get_credentials()

    response = requests.post(
        f"{BASE_URL}/{user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": token,
        },
        timeout=60,
    )

    response.raise_for_status()
    data = response.json()

    if "id" not in data:
        raise RuntimeError(f"Container creation failed: {data}")

    logger.info("Reel container created.")
    return data["id"]


def wait_for_processing(container_id, max_wait=180):
    token, _ = get_credentials()
    deadline = time.time() + max_wait

    while time.time() < deadline:
        response = requests.get(
            f"{BASE_URL}/{container_id}",
            params={
                "fields": "status_code,status",
                "access_token": token,
            },
            timeout=30,
        )

        response.raise_for_status()
        data = response.json()
        status = data.get("status_code")

        logger.info("Instagram processing status: %s", status)

        if status == "FINISHED":
            return True

        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(
                f"Instagram processing failed: {data.get('status')}"
            )

        time.sleep(5)

    raise TimeoutError("Instagram processing timed out.")


def publish_reel(container_id):
    token, user_id = get_credentials()

    response = requests.post(
        f"{BASE_URL}/{user_id}/media_publish",
        data={
            "creation_id": container_id,
            "access_token": token,
        },
        timeout=60,
    )

    response.raise_for_status()
    data = response.json()

    media_id = data.get("id")

    if not media_id:
        raise RuntimeError(f"Instagram publish failed: {data}")

    logger.info("Instagram Reel published. Media ID received.")
    return media_id


def publish_video(video_url, caption):
    logger.info("Starting Instagram Reel publishing.")

    container_id = create_reel_container(video_url, caption)

    wait_for_processing(container_id)

    media_id = publish_reel(container_id)

    return {
        "container_id": container_id,
        "instagram_media_id": media_id,
        "status": "published",
    }


if __name__ == "__main__":
    print("Instagram Publisher module ready.")
