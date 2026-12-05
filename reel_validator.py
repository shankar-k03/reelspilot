import logging
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

TIMEOUT = 30


def validate_reel(video_url):
    if not video_url:
        return False, "Video URL is empty."

    if urlparse(video_url).scheme.lower() != "https":
        return False, "Video URL must use HTTPS."

    response = None

    try:
        response = requests.get(
            video_url,
            headers={"Range": "bytes=0-1023"},
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=True
        )

        # Do not accept a secure URL that redirects to an insecure endpoint.
        if urlparse(response.url).scheme.lower() != "https":
            return False, "Video URL redirected to a non-HTTPS address."

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        valid_status = response.status_code in (200, 206)
        valid_type = (
            "video/" in content_type
            or "application/octet-stream" in content_type
        )

        if not valid_status:
            return False, (
                f"Video URL returned HTTP {response.status_code}"
            )

        if not valid_type:
            return False, (
                f"Invalid video content type: {content_type}"
            )

        logger.info("Video URL validation successful.")
        return True, "Video is accessible."

    except requests.RequestException as error:
        logger.error("Video validation failed: %s", error)
        return False, str(error)

    finally:
        if response is not None:
            response.close()


if __name__ == "__main__":
    print("Reel validator module ready.")
