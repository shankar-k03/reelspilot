import requests

def validate_reel(video_url):
    if not video_url:
        return False, "Video URL is missing."

    try:
        response = requests.get(
            video_url,
            headers={"Range": "bytes=0-0"},
            stream=True,
            timeout=30
        )

        if response.status_code not in (200, 206):
            response.close()
            return False, f"Video URL returned {response.status_code}"

        content_type = response.headers.get("Content-Type", "")

        if "video" not in content_type.lower():
            response.close()
            return False, f"Invalid content type: {content_type}"

        response.close()
        return True, "Video passed validation."

    except requests.RequestException as error:
        return False, f"Video validation failed: {error}"
