import logging
import requests

logger = logging.getLogger(__name__)


def validate_reel(video_url):
    if not video_url:
        return False, "Video URL is empty."

    try:
        response = requests.get(
            video_url,
            headers={"Range": "bytes=0-1023"},
            timeout=30,
            stream=True
        )

        content_type = response.headers.get("Content-Type", "").lower()

        valid_status = response.status_code in (200, 206)
        valid_type = "video" in content_type or "octet-stream" in content_type

        if not valid_status:
            response.close()
            return False, f"Video URL returned HTTP {response.status_code}"

        if not valid_type:
            response.close()
            return False, f"Invalid video content type: {content_type}"

        response.close()

        logger.info("Video URL validation successful.")
        return True, "Video is accessible."

    except requests.RequestException as error:
        logger.error("Video validation failed: %s", error)
        return False, str(error)


if __name__ == "__main__":
    print("Reel validator module ready.")
