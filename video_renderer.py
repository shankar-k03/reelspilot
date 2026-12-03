
import subprocess
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")
OUTPUT_DIR.mkdir(exist_ok=True)


def render_video(script, scene_images, output_file="generated_reel.mp4"):
    scenes = script["scenes"]

    if len(scenes) != len(scene_images):
        raise ValueError("Scene count and image count do not match.")

    clips = []

    for index, (scene, image_path) in enumerate(
        zip(scenes, scene_images)
    ):
        image_path = Path(image_path)

        if not image_path.exists():
            raise FileNotFoundError(image_path)

        duration = int(scene["duration"])
        clip_path = OUTPUT_DIR / f"clip_{index:02d}.mp4"

        command = [
            "ffmpeg", "-y",
            "-loop", "1",
            "-i", str(image_path),
            "-t", str(duration),
            "-vf",
            (
                "scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,"
                "zoompan=z='min(zoom+0.0015,1.12)':"
                "d=1:s=1080x1920:fps=30,"
                "setsar=1"
            ),
            "-an",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "23",
            "-pix_fmt", "yuv420p",
            str(clip_path)
        ]

        subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True
        )

        clips.append(clip_path)

        logger.info("Rendered scene %s/%s", index + 1, len(scenes))

    concat_file = OUTPUT_DIR / "concat_list.txt"

    with concat_file.open("w", encoding="utf-8") as file:
        for clip in clips:
            safe_path = clip.resolve().as_posix().replace("'", "'\\''")
            file.write(f"file '{safe_path}'\n")

    output_path = Path(output_file)

    command = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_file),
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output_path)
    ]

    subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True
    )

    logger.info("Video rendered: %s", output_path)

    return str(output_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Video Renderer ready.")
