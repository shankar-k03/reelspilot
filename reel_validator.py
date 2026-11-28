import requests

def validate_reel(video_url):
    if not video_url:
        return False, "Video URL is missing."

    try:
        response = requests.head(
            video_url,
            allow_redirects=True,
            timeout=30
        )

        if response.status_code != 200:
            return False, f"Video URL returned {response.status_code}"

        content_type = response.headers.get("Content-Type", "")

        if "video" not in content_type.lower():
            return False, f"Invalid content type: {content_type}"

        content_length = int(response.headers.get("Content-Length", 0))

        if content_length == 0:
            return False, "Video is empty or size unavailable."

        return True, "Video passed validation."

    except requests.RequestException as error:
        return False, f"Video validation failed: {error}"
