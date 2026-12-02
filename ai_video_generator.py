
import os
import requests
import subprocess
import base64
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from PIL import Image
from io import BytesIO
from database import get_database

BUCKET = "reels-queue"
IST = ZoneInfo("Asia/Kolkata")


def get_time_slot():
    schedule = os.getenv("SCHEDULE_CRON", "").strip()

    if schedule == "30 3 * * *":
        return "morning"

    if schedule == "30 12 * * *":
        return "evening"

    # Manual workflow runs use the current India time.
    now = datetime.now(IST)
    return "morning" if now.hour < 13 or (
        now.hour == 13 and now.minute < 30
    ) else "evening"


def generate_daily_reel():
    db = get_database()

    now = datetime.now(IST)
    today = now.date().isoformat()
    slot = get_time_slot()

    reel_id = f"reel_{now.strftime('%Y%m%d')}_{slot}"
    filename = f"{reel_id}.mp4"

    existing = (
        db.table("reelspilot_queue")
        .select("id")
        .eq("id", reel_id)
        .execute()
    )

    if existing.data:
        print(f"{slot.capitalize()} Reel already exists. Skipping.")
        return

    worker_url = os.environ.get("CLOUDFLARE_AI_URL")

    if not worker_url:
        raise RuntimeError("CLOUDFLARE_AI_URL is missing.")

    prompt = (
        "Vertical cinematic photography, peaceful mountain landscape at sunrise, "
        "golden sunlight, mist flowing through green mountains, ultra realistic, "
        "beautiful composition, inspiring atmosphere, cinematic color grading, "
        "no text, no watermark"
    )

    image_path = Path("daily_image.jpg")
    video_path = Path(filename)

    try:
        print(f"Generating {slot} Reel through Cloudflare...")

        response = requests.post(
            worker_url.rstrip("/"),
            json={"prompt": prompt},
            timeout=180
        )
        response.raise_for_status()

        encoded_data = response.content.decode("utf-8").strip()

        if encoded_data.startswith("data:"):
            encoded_data = encoded_data.split(",", 1)[1]

        image_bytes = base64.b64decode(encoded_data)

        image = Image.open(BytesIO(image_bytes))
        image.load()
        image = image.convert("RGB")
        image.save(image_path, format="JPEG", quality=95)

        print("Creating Reel with FFmpeg...")

        video_filter = (
            "scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,"
            "zoompan=z='min(zoom+0.0005,1.12)':"
            "x='iw/2-(iw/zoom/2)':"
            "y='ih/2-(ih/zoom/2)':"
            "d=125:s=1080x1920:fps=25,"
            "format=yuv420p"
        )

        command = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", str(image_path),
            "-vf", video_filter,
            "-t", "5",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(video_path)
        ]

        subprocess.run(command, check=True, timeout=180)

        print("Uploading video to private Supabase Storage...")

        video_bytes = video_path.read_bytes()

        storage = db.storage.from_(BUCKET)

        storage.upload(
            filename,
            video_bytes,
            file_options={
                "content-type": "video/mp4",
                "upsert": "true"
            }
        )

        signed_result = storage.create_signed_url(filename, 86400)
        signed_url = (
            signed_result.get("signedURL")
            or signed_result.get("signedUrl")
        )

        if not signed_url:
            raise RuntimeError(
                f"Could not create signed video URL: {signed_result}"
            )

        db.table("reelspilot_queue").insert({
            "id": reel_id,
            "video_filename": filename,
            "caption": (
                "Small steps every day. Keep growing. "
                "🌱 #motivation #growth"
            ),
            "scheduled_date": today,
            "status": "pending",
            "attempts": 0,
            "storage_path": filename,
            "public_url": signed_url,
            "deleted_from_storage": False
        }).execute()

        print(f"{slot.capitalize()} Reel generated and queued: {reel_id}")

    finally:
        image_path.unlink(missing_ok=True)
        video_path.unlink(missing_ok=True)


if __name__ == "__main__":
    generate_daily_reel()
