
import asyncio
import logging
from pathlib import Path

import edge_tts

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")
OUTPUT_DIR.mkdir(exist_ok=True)


async def generate_voice_async(script, output_file):
    narration = " ".join(
        scene["narration"].strip()
        for scene in script["scenes"]
        if scene.get("narration")
    )

    if not narration:
        raise ValueError("No narration found in script.")

    communicate = edge_tts.Communicate(
        text=narration,
        voice="en-US-AriaNeural",
        rate="+5%",
        volume="+0%"
    )

    await communicate.save(str(output_file))


def generate_voice(script):
    output_file = OUTPUT_DIR / "voiceover.mp3"

    asyncio.run(generate_voice_async(script, output_file))

    logger.info("Voiceover generated: %s", output_file)

    return str(output_file)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Voice Generator ready.")

