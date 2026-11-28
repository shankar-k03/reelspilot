
import os
import time
import requests
from datetime import date
from database import get_database

BASE_URL = "https://apihub.agnes-ai.com"
MODEL = "agnes-video-2.5-flash"
BUCKET = "reels-queue"


def generate_daily_reel():
    key = os.environ["AGNES_API_KEY"]
    db = get_database()

    reel_id = f"reel_{date.today().strftime('%Y%m%d')}"
    filename = f"{reel_id}.mp4"

    existing = db.table("reelspilot_queue").select("id").eq("id", reel_id).execute()
    if existing.data:
        print("Today's Reel already exists. Skipping generation.")
        return

    prompt = (
        "Create a beautiful cinematic vertical 9:16 motivational video. "
        "Theme: personal growth, patience, and consistency. "
        "Show realistic nature visuals, smooth cinematic movement, "
        "soft lighting, inspiring atmosphere. No logos, no watermark, "
        "no text. Make the visuals unique."
    )

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json"
    }

    print("Sending video generation request to Agnes AI...")

    response = requests.post(
        f"{BASE_URL}/v1/videos",
        headers=headers,
        json={
            "model": MODEL,
            "prompt": prompt,
            "mode": "text",
            "seconds": "5",
            "size": "720P",
            "aspect_ratio": "9:16",
            "n": 1
        },
        timeout=60
    )

    print("API HTTP status:", response.status_code)
    print("API response:", response.text[:1500])
    response.raise_for_status()

    data = response.json()
    video_id = data.get("video_id")

    if not video_id:
        raise RuntimeError(f"API did not return video_id: {data}")

    print("Video generation started. ID:", video_id)

    video_url = None

    for attempt in range(60):
        result = requests.get(
            f"{BASE_URL}/agnesapi",
            params={"video_id": video_id, "model_name": MODEL},
            headers=headers,
            timeout=30
        )

        print(f"Polling {attempt + 1}/60 | HTTP {result.status_code}")
        result.raise_for_status()

        status_data = result.json()
        status = status_data.get("status")

        print("Generation status:", status)

        if status == "completed":
            video_url = status_data.get("url")
            break

        if status == "failed":
            raise RuntimeError(f"Video generation failed: {status_data}")

        time.sleep(10)

    if not video_url:
        raise TimeoutError("Video generation timed out.")

    print("Downloading generated video...")

    video_response = requests.get(video_url, timeout=120)
    video_response.raise_for_status()
    video_bytes = video_response.content

    if not video_bytes:
        raise RuntimeError("Downloaded video is empty.")

    print("Video downloaded. Size:", len(video_bytes), "bytes")
    print("Uploading to Supabase Storage...")

    db.storage.from_(BUCKET).upload(
        filename,
        video_bytes,
        file_options={"content-type": "video/mp4", "upsert": "true"}
    )

    public_url = db.storage.from_(BUCKET).get_public_url(filename)

    print("Video uploaded successfully.")

    db.table("reelspilot_queue").upsert({
        "id": reel_id,
        "video_filename": filename,
        "caption": "Small steps every day. Keep growing. 🌱 #motivation #growth",
        "scheduled_date": date.today().isoformat(),
        "status": "pending",
        "attempts": 0,
        "storage_path": filename,
        "public_url": public_url,
        "deleted_from_storage": False
    }).execute()

    print("AI Reel successfully generated and added to queue!")


if __name__ == "__main__":
    generate_daily_reel()
