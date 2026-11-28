import os
import time
import requests

BASE_URL = "https://apihub.agnes-ai.com"
MODEL = "agnes-video-2.5-flash"

def generate_video(prompt):
    key = os.environ["AGNES_API_KEY"]

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": MODEL,
        "prompt": prompt,
        "mode": "text",
        "seconds": "5",
        "size": "720P",
        "aspect_ratio": "9:16",
        "n": 1
    }

    response = requests.post(
        f"{BASE_URL}/v1/videos",
        headers=headers,
        json=payload,
        timeout=60
    )
    response.raise_for_status()

    data = response.json()
    video_id = data.get("video_id") or data.get("id")

    if not video_id:
        raise RuntimeError(f"Video task ID missing: {data}")

    print("AI video generation started.")

    for _ in range(60):
        result = requests.get(
            f"{BASE_URL}/agnesapi",
            params={
                "video_id": video_id,
                "model_name": MODEL
            },
            headers=headers,
            timeout=30
        )
        result.raise_for_status()
        status = result.json()

        if status.get("status") == "completed":
            video_url = status.get("url") or status.get("video_url")
            if video_url:
                return video_url

        if status.get("status") == "failed":
            raise RuntimeError(f"AI video generation failed: {status}")

        time.sleep(10)

    raise TimeoutError("AI video generation timed out.")
