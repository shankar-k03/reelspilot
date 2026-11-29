
import os
import requests
import subprocess
import base64
from datetime import date
from pathlib import Path
from PIL import Image
from io import BytesIO
from database import get_database

BUCKET = "reels-queue"


def generate_daily_reel():
    db = get_database()

    reel_id = f"reel_{date.today().strftime('%Y%m%d')}"
    filename = f"{reel_id}.mp4"

    existing = (
        db.table("reelspilot_queue")
        .select("id")
        .eq("id", reel_id)
        .execute()
    )

    if existing.data:
        print("Today's Reel already exists. Skipping.")
        return

    worker_url = os.environ["CLOUDFLARE_AI_URL"].rstrip("/")

    prompt = (
        "Vertical cinematic photography, peaceful mountain landscape at sunrise, "
        "golden sunlight, mist flowing through green mountains, ultra realistic, "
        "beautiful composition, inspiring atmosphere, cinematic color grading, "
        "no text, no watermark"
    )

    print("Generating AI image through Cloudflare...")

    response = requests.post(
        worker_url,
        json={"prompt": prompt},
        timeout=180
    )
    response.raise_for_status()

    print("Cloudflare response received.")
    print("Content-Type:", response.headers.get("Content-Type"))

    # Cloudflare is returning Base64-encoded image data
    raw_data = response.content

    try:
        # Convert bytes to text and remove whitespace
        encoded_data = raw_data.decode("utf-8").strip()

        # Remove data URI prefix if present
        if encoded_data.startswith("data:"):
            encoded_data = encoded_data.split(",", 1)[1]

        # Decode Base64 into actual image bytes
        image_bytes = base64.b64decode(encoded_data)

        # Validate image
        image = Image.open(BytesIO(image_bytes))
        image.load()
        image = image.convert("RGB")

    except Exception as error:
        print("Image decoding failed.")
        print("Response preview:", response.text[:200])
        raise RuntimeError(f"Cloudflare image decoding error: {error}")

    image_path = Path("daily_image.jpg")
    video_path = Path(filename)

    # Save a clean JPEG
    image.save(image_path, format="JPEG", quality=95)

    print("Image validated successfully:", image_path.stat().st_size, "bytes")

    print("Creating cinematic Reel with FFmpeg...")

    command = [
        "ffmpeg", "-y",
        "-loop", "1",
        "-i", str(image_path),
        "-vf",
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "zoompan=z='min(zoom+0.0005,1.12)':d=125:"
        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2):"
        "s=1080x1920,"
        "fps=25,format=yuv420p",
        "-t", "5",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-pix_fmt", "yuv420p",
        str(video_path)
    ]

    subprocess.run(
        command,
        check=True,
        timeout=180
    )

    print("Video created successfully.")

    # Upload video to Supabase
    video_bytes = video_path.read_bytes()

    db.storage.from_(BUCKET).upload(
        filename,
        video_bytes,
        file_options={
            "content-type": "video/mp4",
            "upsert": "true"
        }
    )

    public_url = db.storage.from_(BUCKET).get_public_url(filename)

    # Add video to publishing queue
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

    image_path.unlink(missing_ok=True)
    video_path.unlink(missing_ok=True)

    print("AI Reel generated and queued successfully!")


if __name__ == "__main__":
    generate_daily_reel()
