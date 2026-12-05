import logging
import shutil
import subprocess
from pathlib import Path

from motion_graphics import generate_motion_frames

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")
OUTPUT_DIR.mkdir(exist_ok=True)

TRANSITION_SECONDS = 0.35


def _run(command, label):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        details = (result.stderr or result.stdout or "Unknown FFmpeg error")[-5000:]
        raise RuntimeError(f"{label} failed:\n{details}")


def _render_animated_scene(scene, image_path, index):
    image_path = Path(image_path)
    if not image_path.exists():
        raise FileNotFoundError(image_path)

    duration = float(scene["duration"])
    if duration <= TRANSITION_SECONDS:
        raise ValueError("Every scene must be longer than the transition.")

    frames_dir = OUTPUT_DIR / f"motion_scene_{index:02d}"
    shutil.rmtree(frames_dir, ignore_errors=True)
    generate_motion_frames(scene, index, frames_dir)

    clip_path = OUTPUT_DIR / f"clip_{index:02d}.mp4"
    frame_pattern = str(frames_dir / "frame_%05d.png")

    # Keep the realistic scene as the background and composite transparent
    # hand-drawn sketch annotations over it. No character layer.
    filter_graph = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,fps=30,setsar=1[background];"
        "[1:v]scale=1080:1920:flags=lanczos,fps=30[animation];"
        "[background][animation]overlay=0:0:shortest=1,"
        "format=yuv420p[out]"
    )

    command = [
        "ffmpeg", "-y",
        "-loop", "1", "-framerate", "30", "-i", str(image_path),
        "-framerate", "15", "-i", frame_pattern,
        "-filter_complex", filter_graph,
        "-map", "[out]", "-t", str(duration),
        "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "23", "-pix_fmt", "yuv420p", "-r", "30",
        "-movflags", "+faststart", str(clip_path)
    ]
    try:
        _run(command, f"Animated scene {index}")
    finally:
        shutil.rmtree(frames_dir, ignore_errors=True)

    logger.info("Rendered realistic scene with sketch annotations %s", index)
    return clip_path


def render_video(script, scene_images, output_file="generated_reel.mp4"):
    scenes = script["scenes"]
    if len(scenes) != len(scene_images):
        raise ValueError("Scene count and image count do not match.")

    clips = []
    durations = []

    for index, (scene, image_path) in enumerate(zip(scenes, scene_images), start=1):
        clip = _render_animated_scene(scene, image_path, index)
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

    _run(command, "Final animated video render")
    logger.info("Animated video rendered: %s", output_path)
    return str(output_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot free animated video renderer ready.")
