import os
import base64
import logging
import time
from pathlib import Path
from io import BytesIO

import requests
from PIL import Image

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")
MAX_IMAGE_ATTEMPTS = 4
SIZE = (1080, 1920)


def generate_scene_image(prompt, scene_number):
    api_url = os.getenv("CLOUDFLARE_AI_URL", "").strip()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not api_url:
        raise RuntimeError("CLOUDFLARE_AI_URL is missing; refusing to publish fallback artwork.")

    full_prompt = f"""
Create a high-quality, photorealistic cinematic still for a vertical 9:16 educational storytelling video.

Exact scene to depict: {prompt}

VISUAL REQUIREMENTS:
- Use realistic photography or cinematic 3D realism, natural materials, believable environments and physically plausible lighting.
- Show real-world objects, locations, people only when the scene requires them; no mascot or recurring cartoon character.
- Match the exact action, objects and idea described in the scene.
- Compose for a phone screen with one clear visual focal point and useful depth.
- Vary camera angle and environment between scenes while keeping a coherent premium visual style.
- Keep the frame visually clean and natural, with the subject and environment clearly visible.
- No text, captions, letters, logos, watermarks, circles, arrows, pointers, outlines, highlights, diagrams, charts, stickers, labels, UI elements, graphic shapes or overlay annotations.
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
                    raise RuntimeError("Cloudflare daily image quota exhausted; refusing to publish fallback artwork.")
                raise requests.HTTPError(
                    f"Image service returned HTTP {response.status_code}: {detail}",
                    response=response,
                )
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if "application/json" in content_type:
                try:
                    payload = response.json()
                except ValueError as error:
                    raise RuntimeError("Image endpoint returned invalid JSON.") from error
                if isinstance(payload, dict):
                    image_data = (
                        payload.get("image_base64")
                        or payload.get("image")
                        or payload.get("data")
                    )
                else:
                    image_data = None
                if isinstance(image_data, dict):
                    image_data = image_data.get("base64") or image_data.get("data")
                if not isinstance(image_data, str) or not image_data.strip():
                    raise RuntimeError(
                        "Image endpoint JSON must contain image_base64, image, or data as base64."
                    )
                image_data = image_data.strip().encode("ascii")
            else:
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
        raise RuntimeError(f"Cloud image generation failed for scene {scene_number}: {last_error}")

    if image_data.startswith(b"data:"):
        header, separator, payload = image_data.partition(b",")
        if not separator or b";base64" not in header.lower():
            raise RuntimeError("Image data URL must use base64 encoding.")
        image_data = payload

    try:
        if image_data.startswith(bytes([137, 80, 78, 71])) or image_data.startswith(bytes([255, 216, 255])) or image_data.startswith(b"RIFF"):
            decoded = image_data
        else:
            compact = b"".join(image_data.split())
            decoded = base64.b64decode(compact, validate=True)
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
        raise RuntimeError(f"Cloud image response for scene {scene_number} was invalid: {error}") from error


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Scene Generator ready.")
