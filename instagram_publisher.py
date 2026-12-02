import os
import time
import logging
import requests

API_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
BASE_URL = f"https://graph.instagram.com/{API_VERSION}"

logger = logging.getLogger(__name__)

TIMEOUT = 60


def get_credentials():
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN")
    user_id = os.getenv("INSTAGRAM_USER_ID")
    logger.info(
    "Instagram User ID loaded: %s",
    user_id if user_id and user_id.isdigit() else "INVALID OR MISSING"
)

    if not token:
        raise RuntimeError("INSTAGRAM_ACCESS_TOKEN is missing.")

    if not user_id:
        raise RuntimeError("INSTAGRAM_USER_ID is missing.")

    user_id = user_id.strip()

    # Prevent username or wrong ID from being used in API URLs
    if not user_id.isdigit():
        raise RuntimeError(
            "INSTAGRAM_USER_ID is invalid. "
            "It must contain only the numeric Instagram Account ID, "
            "not a username, App ID, or Configuration ID."
        )

    return token, user_id


def check_response(response, action):
    try:
        data = response.json()
    except ValueError:
        data = {"response": response.text[:1000]}

    if not response.ok:
        error = data.get("error", data)

        logger.error(
            "%s failed | HTTP %s | %s",
            action,
            response.status_code,
            error
        )

        raise RuntimeError(
            f"{action} failed | HTTP {response.status_code} | {error}"
        )

    return data


def create_reel_container(video_url, caption):
    token, user_id = get_credentials()

    logger.info("Creating Instagram Reel container...")

    response = requests.post(
        f"{BASE_URL}/{user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": token,
        },
        timeout=TIMEOUT,
    )

    data = check_response(response, "Reel container creation")

    container_id = data.get("id")

    if not container_id:
        raise RuntimeError(
            f"Instagram did not return a container ID: {data}"
        )

    logger.info("Reel container created successfully.")

    return container_id


def wait_for_processing(container_id, max_wait=180):
    token, _ = get_credentials()
    deadline = time.time() + max_wait

    logger.info("Waiting for Instagram video processing...")

    while time.time() < deadline:
        response = requests.get(
            f"{BASE_URL}/{container_id}",
            params={
                "fields": "status_code,status",
                "access_token": token,
            },
            timeout=30,
        )

        data = check_response(response, "Container status check")
        status = data.get("status_code")

        logger.info("Instagram processing status: %s", status)

        if status == "FINISHED":
            logger.info("Video processing completed.")
            return True

        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(
                f"Instagram video processing failed: {data.get('status')}"
            )

        time.sleep(5)

    raise TimeoutError(
        "Instagram video processing timed out."
    )


def publish_reel(container_id):
    token, user_id = get_credentials()

    logger.info("Publishing Reel...")

    response = requests.post(
        f"{BASE_URL}/{user_id}/media_publish",
        data={
            "creation_id": container_id,
            "access_token": token,
        },
        timeout=TIMEOUT,
    )

    data = check_response(response, "Reel publishing")

    media_id = data.get("id")

    if not media_id:
        raise RuntimeError(
            f"Instagram did not return a published media ID: {data}"
        )

    logger.info("Reel published successfully.")

    return media_id


def publish_video(video_url, caption):
    logger.info("Starting Instagram publishing process.")

    # Stage 1: Create container
    container_id = create_reel_container(video_url, caption)

    # Stage 2: Wait until video processing finishes
    wait_for_processing(container_id)

    # Stage 3: Publish
    media_id = publish_reel(container_id)

    return {
        "container_id": container_id,
        "instagram_media_id": media_id,
        "status": "published",
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("Instagram Publisher module ready.")
