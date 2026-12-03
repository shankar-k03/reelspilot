import asyncio
import json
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

    word_timings = []
    audio_bytes = bytearray()

    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_bytes.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            data = chunk["data"]
            word_timings.append({
                "text": data.get("text", ""),
                "start": float(data["offset"]) / 10_000_000,
                "duration": float(data["duration"]) / 10_000_000
            })

    if not audio_bytes:
        raise RuntimeError("Text-to-speech returned no audio.")

    Path(output_file).write_bytes(audio_bytes)
    timing_file = OUTPUT_DIR / "word_timings.json"
    timing_file.write_text(
        json.dumps(word_timings, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    if not word_timings:
        raise RuntimeError("Text-to-speech returned no word timing data.")

    logger.info("Voiceover and %s word timings generated", len(word_timings))
    return str(output_file)


def generate_voice(script):
    output_file = OUTPUT_DIR / "voiceover.mp3"
    asyncio.run(generate_voice_async(script, output_file))
    logger.info("Voiceover generated: %s", output_file)
    return str(output_file)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Voice Generator ready.")
