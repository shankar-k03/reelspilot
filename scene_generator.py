import os
import base64
import hashlib
import logging
import time
from pathlib import Path
from io import BytesIO

import requests
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")
MAX_IMAGE_ATTEMPTS = 4
SIZE = (1080, 1920)


def _local_scene_image(prompt, scene_number):
    """Create a clean illustrated background locally when the image API is unavailable."""
    seed = int(hashlib.sha256(f"{scene_number}:{prompt}".encode()).hexdigest()[:8], 16)
    palette = [
        ((17, 34, 66), (40, 91, 112), (246, 184, 96)),
        ((35, 31, 73), (76, 66, 121), (117, 220, 194)),
        ((20, 55, 62), (45, 112, 108), (255, 202, 120)),
        ((54, 39, 70), (111, 68, 93), (255, 177, 145)),
    ]
    top, bottom, accent = palette[(seed + scene_number) % len(palette)]
    image = Image.new("RGB", SIZE)
    pixels = image.load()

    # Smooth vertical gradient.
    for y in range(SIZE[1]):
        t = y / (SIZE[1] - 1)
        color = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        for x in range(SIZE[0]):
            pixels[x, y] = color

    draw = ImageDraw.Draw(image, "RGBA")
    # Soft oversized shapes create depth while leaving the lower-middle clear
    # for the separately rendered animated character.
    draw.ellipse((650, 180, 1280, 810), fill=(*accent, 35))
    draw.ellipse((-260, 690, 420, 1370), fill=(255, 255, 255, 18))
    draw.rounded_rectangle((95, 220, 985, 1120), radius=70,
                           fill=(255, 255, 255, 18),
                           outline=(*accent, 125), width=5)

    lower = prompt.lower()
    cx, cy = 540, 665
    if any(word in lower for word in ("clock", "time", "minute", "schedule", "deadline")):
        draw.ellipse((cx-190, cy-190, cx+190, cy+190),
                     fill=(12, 27, 49, 150), outline=(*accent, 255), width=18)
        for angle in range(0, 360, 30):
            import math
            import math as _math
            rad = _math.radians(angle - 90)
            x1, y1 = cx + int(155*_math.cos(rad)), cy + int(155*_math.sin(rad))
            x2, y2 = cx + int(175*_math.cos(rad)), cy + int(175*_math.sin(rad))
            draw.line((x1, y1, x2, y2), fill=(255,255,255,220), width=8)
        draw.line((cx, cy, cx, cy-112), fill=(255,255,255,255), width=18)
        draw.line((cx, cy, cx+95, cy+35), fill=(*accent,255), width=18)
        draw.ellipse((cx-16, cy-16, cx+16, cy+16), fill=(255,255,255,255))
    elif any(word in lower for word in ("book", "read", "learn", "habit", "study")):
        draw.polygon([(cx-225,cy-150),(cx-15,cy-105),(cx-15,cy+180),(cx-225,cy+130)],
                     fill=(245,235,211,245), outline=(*accent,255))
        draw.polygon([(cx+15,cy-105),(cx+225,cy-150),(cx+225,cy+130),(cx+15,cy+180)],
                     fill=(255,248,226,245), outline=(*accent,255))
        for yy in (cy-55, cy+5, cy+65):
            draw.line((cx-175,yy,cx-55,yy+24), fill=(70,85,105,150), width=8)
            draw.line((cx+55,yy+24,cx+175,yy), fill=(70,85,105,150), width=8)
    elif any(word in lower for word in ("step", "progress", "start", "task", "procrastination")):
        for i, width in enumerate((170, 270, 370, 470)):
            x = cx - 235 + i*38
            y = cy + 170 - i*115
            draw.rounded_rectangle((x,y,x+width,y+95), radius=22,
                                   fill=(*accent, 225-i*25))
        draw.ellipse((cx+120,cy-275,cx+260,cy-135), fill=(255,255,255,220))
    else:
        draw.ellipse((cx-175,cy-175,cx+175,cy+175),
                     fill=(*accent,210), outline=(255,255,255,210), width=12)
        draw.ellipse((cx-95,cy-95,cx+95,cy+95), fill=(*top,255))
        draw.arc((cx-270,cy-270,cx+270,cy+270), 200, 520,
                 fill=(255,255,255,180), width=12)

    # Small decorative particles, deterministic for reproducible scenes.
    import random
    rng = random.Random(seed)
    for _ in range(38):
        x, y = rng.randint(35, 1045), rng.randint(80, 1780)
        r = rng.randint(3, 10)
        draw.ellipse((x-r,y-r,x+r,y+r), fill=(255,255,255,rng.randint(35,100)))

    output_path = OUTPUT_DIR / f"scene_{scene_number:02d}.jpg"
    image.save(output_path, "JPEG", quality=90)
    logger.warning("Using local illustrated fallback for scene %s (no external image quota used).", scene_number)
    return str(output_path)


def generate_scene_image(prompt, scene_number):
    api_url = os.getenv("CLOUDFLARE_AI_URL", "").strip()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not api_url:
        logger.warning("CLOUDFLARE_AI_URL is missing; switching to local scene artwork.")
        return _local_scene_image(prompt, scene_number)

    full_prompt = f"""
Create one frame from a polished 2D animated educational explainer in vertical 9:16 format.

Scene description: {prompt}

Visual identity:
- Premium hand-crafted 2D cartoon storybook animation, like a polished
  educational animated short, not a static infographic or photo montage.
- Rich illustrated setting with layered foreground, middle-ground and background.
- Warm cinematic lighting, expressive color, clean outlines and soft painted texture.
- Treat this as one continuous story world; use a consistent palette and recurring
  locations/props when the screenplay calls for them.
- The video renderer adds the same animated main protagonist in the lower-middle
  foreground, so keep that area clear of people and important text.
- Show the story through large readable props, environmental details, visual
  metaphors and supporting objects that match this exact scene's action.
- Change the environment and prop arrangement meaningfully between scenes.
- Compose for a phone screen in vertical 9:16; keep key story objects large.
- No photorealism, no stock-photo look, no random decorative clutter.
- No written words, captions, letters, logos or watermarks.
"""

    last_error = None
    image_data = None

    for attempt in range(1, MAX_IMAGE_ATTEMPTS + 1):
        try:
            response = requests.post(
                api_url.rstrip("/"),
                json={"prompt": full_prompt},
                timeout=(20, 180),
            )
            if response.status_code >= 500 or response.status_code == 429:
                detail = response.text[:700]
                # A hard quota error will not improve with retries.
                if "daily free allocation" in detail.lower() or "4006" in detail:
                    logger.warning("Cloudflare daily image quota exhausted; using local artwork.")
                    return _local_scene_image(prompt, scene_number)
                raise requests.HTTPError(
                    f"Image service returned HTTP {response.status_code}: {detail}",
                    response=response,
                )
            response.raise_for_status()
            image_data = response.content.strip()
            break
        except (requests.RequestException, requests.Timeout) as error:
            last_error = error
            if attempt == MAX_IMAGE_ATTEMPTS:
                break
            wait_seconds = min(5 * attempt, 20)
            logger.warning(
                "Scene %s image request failed (attempt %s/%s): %s. Retrying in %ss.",
                scene_number, attempt, MAX_IMAGE_ATTEMPTS, error, wait_seconds
            )
            time.sleep(wait_seconds)

    if image_data is None:
        logger.warning("Cloud image generation failed (%s); using local artwork.", last_error)
        return _local_scene_image(prompt, scene_number)

    if image_data.startswith(b"data:"):
        image_data = image_data.split(b",", 1)[-1]

    try:
        decoded = base64.b64decode(image_data, validate=True)
        with Image.open(BytesIO(decoded)) as image:
            image.verify()
        with Image.open(BytesIO(decoded)) as image:
            image = image.convert("RGB")
            image = image.resize(SIZE)
            output_path = OUTPUT_DIR / f"scene_{scene_number:02d}.jpg"
            image.save(output_path, "JPEG", quality=92)
        logger.info("Generated scene %s", scene_number)
        return str(output_path)
    except Exception as error:
        logger.warning("Cloud image response was invalid (%s); using local artwork.", error)
        return _local_scene_image(prompt, scene_number)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Scene Generator ready.")
