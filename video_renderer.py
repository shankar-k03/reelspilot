import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")
OUTPUT_DIR.mkdir(exist_ok=True)

TRANSITION_SECONDS = 0.35


def _run(command, label):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        details = (result.stderr or result.stdout or "Unknown FFmpeg error")[-5000:]
        raise RuntimeError(f"{label} failed:\n{details}")


def _render_clean_scene(scene, image_path, index):
    """Render the generated photograph with subtle camera movement and no overlays."""
    image_path = Path(image_path)
    if not image_path.exists():
        raise FileNotFoundError(image_path)

    duration = float(scene["duration"])
    if duration <= TRANSITION_SECONDS:
        raise ValueError("Every scene must be longer than the transition.")

    clip_path = OUTPUT_DIR / f"clip_{index:02d}.mp4"
    total_frames = max(1, int(round(duration * 30)))
    # Slow Ken Burns-style push-in only: no circles, arrows, drawings,
    # annotation layers, stickers, shapes, or graphic overlays.
    video_filter = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        f"zoompan=z='min(zoom+0.00035,1.05)':d={total_frames}:"
        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        "s=1080x1920:fps=30,"
        "setsar=1,format=yuv420p"
    )
    command = [
        "ffmpeg", "-y",
        "-loop", "1", "-framerate", "30", "-i", str(image_path),
        "-vf", video_filter, "-t", str(duration),
        "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "23", "-pix_fmt", "yuv420p", "-r", "30",
        "-movflags", "+faststart", str(clip_path)
    ]
    _run(command, f"Clean scene {index}")
    logger.info("Rendered clean cinematic scene %s", index)
    return clip_path


def render_video(script, scene_images, output_file="generated_reel.mp4"):
    scenes = script["scenes"]
    if len(scenes) != len(scene_images):
        raise ValueError("Scene count and image count do not match.")

    clips = []
    durations = []

    for index, (scene, image_path) in enumerate(zip(scenes, scene_images), start=1):
        clip = _render_clean_scene(scene, image_path, index)
        clips.append(clip)
        durations.append(float(scene["duration"]))

    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if len(clips) == 1:
        command = [
            "ffmpeg", "-y", "-i", str(clips[0]),
            "-c:v", "copy", "-movflags", "+faststart", str(output_path)
        ]
    else:
        inputs = []
        for clip in clips:
            inputs.extend(["-i", str(clip)])

        filters = []
        previous = "[0:v]"
        elapsed = durations[0]
        for index in range(1, len(clips)):
            output_label = f"[xf{index}]"
            offset = elapsed - TRANSITION_SECONDS * index
            transition = "smoothleft" if index % 2 else "fade"
            filters.append(
                f"{previous}[{index}:v]xfade=transition={transition}:"
                f"duration={TRANSITION_SECONDS}:offset={offset:.3f}{output_label}"
            )
            previous = output_label
            elapsed += durations[index]

        command = [
            "ffmpeg", "-y", *inputs,
            "-filter_complex", ";".join(filters),
            "-map", previous,
            "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "23", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(output_path)
        ]

    _run(command, "Final clean video render")
    logger.info("Clean video rendered: %s", output_path)
    return str(output_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot clean cinematic video renderer ready.")
