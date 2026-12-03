import logging
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("generated_scenes")
OUTPUT_DIR.mkdir(exist_ok=True)

TRANSITION_SECONDS = 0.35


def render_video(script, scene_images, output_file="generated_reel.mp4"):
    scenes = script["scenes"]
    if len(scenes) != len(scene_images):
        raise ValueError("Scene count and image count do not match.")

    clips = []
    durations = []

    for index, (scene, image_path) in enumerate(zip(scenes, scene_images)):
        image_path = Path(image_path)
        if not image_path.exists():
            raise FileNotFoundError(image_path)

        duration = float(scene["duration"])
        if duration <= TRANSITION_SECONDS:
            raise ValueError("Every scene must be longer than the transition.")

        clip_path = OUTPUT_DIR / f"clip_{index:02d}.mp4"
        # Alternate gentle push-in and pull-out movement, with a slow horizontal drift.
        if index % 2 == 0:
            zoom = "min(zoom+0.0022,1.16)"
        else:
            zoom = "if(eq(on,1),1.16,max(zoom-0.0022,1.0))"

        vf = (
            "scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,"
            f"zoompan=z='{zoom}':"
            "x='iw/2-(iw/zoom/2)+sin(on/55)*28':"
            "y='ih/2-(ih/zoom/2)+cos(on/65)*34':"
            "d=1:s=1080x1920:fps=30,"
            "setsar=1,format=yuv420p"
        )

        command = [
            "ffmpeg", "-y", "-loop", "1", "-i", str(image_path),
            "-t", str(duration), "-vf", vf,
            "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "23", "-pix_fmt", "yuv420p",
            "-r", "30", str(clip_path)
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        clips.append(clip_path)
        durations.append(duration)
        logger.info("Rendered moving scene %s/%s", index + 1, len(scenes))

    output_path = Path(output_file)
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

    subprocess.run(command, check=True, capture_output=True, text=True)
    logger.info("Video rendered with motion and transitions: %s", output_path)
    return str(output_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("ReelsPilot Video Renderer ready.")
