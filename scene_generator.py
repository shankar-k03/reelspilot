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


def generate_scene_image(prompt, scene_number):
    api_url = os.getenv("CLOUDFLARE_AI_URL", "").strip()

    if not api_url:
        raise RuntimeError("CLOUDFLARE_AI_URL is missing.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    full_prompt = f"""
Create one frame from a polished 2D animated educational explainer in vertical 9:16 format.

Scene description: {prompt}

Visual identity:
- High-quality hand-crafted 2D illustration and motion-graphics look.
- Expressive original cartoon characters with consistent design, proportions and clothing.
- Rich illustrated environments, clear foreground and background layers.
- Warm, thoughtful educational documentary atmosphere.
- Strong visual storytelling: show the idea through character action, objects,
  visual metaphors, simple diagrams and meaningful details.
- Cohesive color palette and clean professional composition across scenes.
- Compose this as a BACKGROUND PLATE for a separate animated character layer.
- Show the environment, objects and visual metaphor; leave the lower-middle foreground visually clear.
- Avoid drawing a large full-body human character in the foreground because the video renderer adds a moving animated character separately.
- Make important props large and easy to understand on a phone screen.
- No photorealistic product photography, no random stock-photo look.
- No written words, captions, letters, logos or watermarks.
"""

    last_error = None
    image_data = None

    # Cloud image inference can occasionally return transient 5xx errors.
    # Retry with a short backoff before failing the Reel generation.
    for attempt in range(1, MAX_IMAGE_ATTEMPTS + 1):
        try:
            response = requests.post(
                api_url.rstrip("/"),
                json={"prompt": full_prompt},
                timeout=(20, 180),
            )
            if response.status_code >= 500 or response.status_code == 429:
                detail = response.text[:500]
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
        raise RuntimeError(
            f"Scene {scene_number} image generation failed after "
            f"{MAX_IMAGE_ATTEMPTS} attempts: {last_error}"
        ) from last_error

    if image_data.startswith(b"data:"):
        image_data = image_data.split(b",", 1)[-1]

    try:
        decoded = base64.b64decode(image_data, validate=True)

        with Image.open(BytesIO(decoded)) as image:
            image.verify()

        with Image.open(BytesIO(decoded)) as image:
            image = image.convert("RGB")
            image = image.resize((1080, 1920))

            output_path = OUTPUT_DIR / f"scene_{scene_number:02d}.jpg"
            image.save(output_path, "JPEG", quality=92)

        logger.info("Generated scene %s", scene_number)
        return str(output_path)

    except Exception as error:
        raise RuntimeError(
            f"Scene {scene_number} image response was not a valid image: {error}"
        ) from error


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Scene Generator ready.")
