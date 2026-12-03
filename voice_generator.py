import asyncio
import json
import logging
import re
import subprocess
from pathlib import Path

import edge_tts

logger = logging.getLogger(__name__)
OUTPUT_DIR = Path("generated_scenes")
OUTPUT_DIR.mkdir(exist_ok=True)


def _estimate_word_timings(script, audio_file):
    """Estimate subtitle timings from the actual generated audio duration."""
    narration = " ".join(
        scene["narration"].strip()
        for scene in script["scenes"]
        if scene.get("narration")
    )
    words = re.findall(r"\\S+", narration)
    if not words:
        raise RuntimeError("No narration words available for subtitle timing.")

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_file)
        ],
        check=True,
        capture_output=True,
        text=True
    )
    total_duration = float(probe.stdout.strip())
    if total_duration <= 0:
        raise RuntimeError("Could not determine generated voice duration.")

    weights = []
    for word in words:
        letters = re.sub(r"[^A-Za-z0-9]", "", word)
        weight = max(1, len(letters)) ** 0.85
        if re.search(r"[,.!?;:]$", word):
            weight += 1.8
        weights.append(weight)

    total_weight = sum(weights)
    timings = []
    current = 0.0
    for word, weight in zip(words, weights):
        duration = total_duration * weight / total_weight
        timings.append({
            "text": word,
            "start": current,
            "duration": duration
        })
        current += duration

    logger.warning(
        "Using estimated word timings based on the generated voice duration."
    )
    return timings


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

    # Use Edge TTS's save method instead of parsing stream chunks.
    # This avoids crashes when a chunk has no "data" field.
    await communicate.save(str(output_file))

    audio_path = Path(output_file)
    if not audio_path.exists() or audio_path.stat().st_size == 0:
        raise RuntimeError("Text-to-speech returned no audio.")

    word_timings = _estimate_word_timings(script, audio_path)

    timing_file = OUTPUT_DIR / "word_timings.json"
    timing_file.write_text(
        json.dumps(word_timings, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    logger.info("Voiceover and %s estimated word timings generated", len(word_timings))
    return str(output_file)


def generate_voice(script):
    output_file = OUTPUT_DIR / "voiceover.mp3"
    asyncio.run(generate_voice_async(script, output_file))
    logger.info("Voiceover generated: %s", output_file)
    return str(output_file)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Voice Generator ready.")
