
import logging
from pathlib import Path

from scene_generator import generate_scene_image
from video_renderer import render_video
from voice_generator import generate_voice
from subtitle_generator import create_subtitle_file, burn_subtitles
from music_selector import select_music
from audio_mixer import mix_audio

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")
OUTPUT_DIR.mkdir(exist_ok=True)


def assemble_reel(script):
    logger.info("Starting complete Reel assembly")

    # 1. Generate scene images
    scene_images = []

    for index, scene in enumerate(script["scenes"], start=1):
        image_path = generate_scene_image(
            scene["visual_prompt"],
            index
        )
        scene_images.append(image_path)

    # 2. Render silent video
    silent_video = render_video(
        script,
        scene_images,
        str(OUTPUT_DIR / "silent_reel.mp4")
    )

    # 3. Generate narration
    voice_file = generate_voice(script)

    # 4. Create and burn subtitles
    subtitle_file = create_subtitle_file(script)

    subtitled_video = burn_subtitles(
        silent_video,
        subtitle_file,
        str(OUTPUT_DIR / "subtitled_reel.mp4")
    )

    # 5. Select matching background music
    music_file = select_music(script)

    # 6. Mix audio
    final_video = mix_audio(
        subtitled_video,
        voice_file,
        music_file,
        str(OUTPUT_DIR / "final_reel.mp4")
    )

    if not Path(final_video).exists():
        raise RuntimeError("Final Reel was not created.")

    logger.info("Final Reel ready: %s", final_video)

    return final_video


if __name__ == "__main__":
    print("ReelsPilot complete video assembly pipeline ready.")
