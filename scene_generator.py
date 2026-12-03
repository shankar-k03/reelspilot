
import os
import base64
import logging
from pathlib import Path
from io import BytesIO

import requests
from PIL import Image

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")


def generate_scene_image(prompt, scene_number):
    api_url = os.getenv("CLOUDFLARE_AI_URL", "").strip()

    if not api_url:
        raise RuntimeError("CLOUDFLARE_AI_URL is missing.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    full_prompt = f"""
Create a high-quality cinematic vertical 9:16 image.

Scene description: {prompt}

Requirements:
- Realistic professional product photography.
- Vertical composition.
- Clear subject and detailed environment.
- Attractive cinematic lighting.
- No text, captions, logos or watermarks.
"""

    response = requests.post(
        api_url.rstrip("/"),
        json={"prompt": full_prompt},
        timeout=120
    )

    response.raise_for_status()

    image_data = response.content.strip()

    if image_data.startswith(b"data:"):
        image_data = image_data.split(b",", 1)[-1]

    try:
        decoded = base64.b64decode(image_data, validate=True)

        with Image.open(BytesIO(decoded)) as image:
            image.verify()

        with Image.open(BytesIO(decoded)) as image:
            image = image.convert("RGB")
            image = image.resize((1080, 1920))

            output_path = (
                OUTPUT_DIR / f"scene_{scene_number:02d}.jpg"
            )

            image.save(
                output_path,
                "JPEG",
                quality=92
            )

        logger.info("Generated scene %s", scene_number)

        return str(output_path)

    except Exception as error:
        raise RuntimeError(
            f"Scene {scene_number} image generation failed: {error}"
        ) from error


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Scene Generator ready.")
