
import os
import time
import logging
import requests

API_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
BASE_URL = f"https://graph.facebook.com/{API_VERSION}"

logger = logging.getLogger(__name__)

TIMEOUT = 60
PROCESSING_TIMEOUT = 600
POLL_INTERVAL = 5


class InstagramPublishUncertain(RuntimeError):
    """The publish request may have reached Instagram; never retry blindly."""



def get_credentials():
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
    user_id = os.getenv("INSTAGRAM_USER_ID", "").strip()

    if not token:
        raise RuntimeError("INSTAGRAM_ACCESS_TOKEN is missing.")

    if not user_id:
        raise RuntimeError("INSTAGRAM_USER_ID is missing.")

    if not user_id.isdigit():
        raise RuntimeError(
            "INSTAGRAM_USER_ID must be the numeric Instagram "
            "Professional Account ID."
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

    if not video_url or not video_url.startswith("https://"):
        raise ValueError("A valid HTTPS video URL is required.")

    logger.info("Creating Instagram Reel container...")

    response = requests.post(
        f"{BASE_URL}/{user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption or "",
            "share_to_feed": "true",
            "access_token": token,
        },
        timeout=TIMEOUT,
    )

    data = check_response(response, "Reel container creation")

    container_id = data.get("id")

    if not container_id:
        raise RuntimeError(
            f"No Instagram container ID returned: {data}"
        )

    logger.info("Reel container created successfully.")

    return container_id


def wait_for_processing(container_id, max_wait=PROCESSING_TIMEOUT):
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

        data = check_response(
            response,
            "Container status check"
        )

        status = data.get("status_code")

        logger.info(
            "Instagram processing status: %s",
            status
        )

        if status == "FINISHED":
            return True

        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(
                f"Instagram processing failed: {data}"
            )

        time.sleep(POLL_INTERVAL)

    raise TimeoutError(
        "Instagram video processing timed out."
    )


def publish_reel(container_id):
    token, user_id = get_credentials()

    logger.info("Publishing Instagram Reel...")

    try:
        response = requests.post(
            f"{BASE_URL}/{user_id}/media_publish",
            data={
                "creation_id": container_id,
                "access_token": token,
            },
            timeout=TIMEOUT,
        )
    except requests.RequestException as error:
        raise InstagramPublishUncertain(
            f"Instagram publish request outcome is unknown: {error}"
        ) from error

    if response.status_code >= 500:
        raise InstagramPublishUncertain(
            f"Instagram returned HTTP {response.status_code} during publish; "
            "the publication outcome must be checked before retrying."
        )

    data = check_response(response, "Reel publishing")

    media_id = data.get("id")

    if not media_id:
        raise InstagramPublishUncertain(
            f"Instagram accepted the publish request but returned no media ID: {data}"
        )

    logger.info("Instagram Reel publishing request accepted.")

    return media_id


def publish_video(video_url, caption):
    logger.info("Starting Instagram publishing process.")

    container_id = create_reel_container(
        video_url,
        caption
    )

    wait_for_processing(container_id)

    media_id = publish_reel(container_id)

    return {
        "container_id": container_id,
        "instagram_media_id": media_id,
        "status": "published",
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("Instagram Publisher module ready.")
