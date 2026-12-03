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
    """Fallback timings when Edge TTS does not emit WordBoundary events."""
    narration = " ".join(
        scene["narration"].strip()
        for scene in script["scenes"]
        if scene.get("narration")
    )
    words = re.findall(r"\S+", narration)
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

    # Weight longer words slightly more and add small pauses after punctuation.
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
        "Edge TTS word boundaries unavailable; using estimated timings."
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
        volume="+0%",
        boundary="WordBoundary"
    )

    word_timings = []
    audio_bytes = bytearray()

    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_bytes.extend(chunk["data"])
        elif chunk.get("type") == "WordBoundary":
            # edge-tts versions may expose timing fields directly on the
            # event, while some versions wrap them in a "data" dictionary.
            data = chunk.get("data")
            if not isinstance(data, dict):
                data = chunk

            text = data.get("text", "")
            offset = data.get("offset")
            duration = data.get("duration")
            if text and offset is not None and duration is not None:
                word_timings.append({
                    "text": text,
                    "start": float(offset) / 10_000_000,
                    "duration": float(duration) / 10_000_000
                })

    if not audio_bytes:
        raise RuntimeError("Text-to-speech returned no audio.")

    Path(output_file).write_bytes(audio_bytes)

    if not word_timings:
        word_timings = _estimate_word_timings(script, output_file)

    timing_file = OUTPUT_DIR / "word_timings.json"
    timing_file.write_text(
        json.dumps(word_timings, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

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
