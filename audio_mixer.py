import subprocess
from pathlib import Path


def _duration(path):
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    duration = float(result.stdout.strip())
    if duration <= 0:
        raise RuntimeError(f"Could not determine media duration: {path}")
    return duration


def mix_audio(video_file, voice_file, music_file, output_file):
    for file in [video_file, voice_file, music_file]:
        if not Path(file).exists():
            raise FileNotFoundError(f"Missing file: {file}")

    video_duration = _duration(video_file)
    voice_duration = _duration(voice_file)
    # Never cut off narration when the generated voice runs longer than the
    # scene timeline. Hold the final video frame until the narration finishes.
    padding = max(0.0, voice_duration - video_duration)
    video_filter = (
        f"[0:v]tpad=stop_mode=clone:stop_duration={padding:.3f}[video];"
        if padding > 0.05
        else "[0:v]null[video];"
    )

    command = [
        "ffmpeg", "-y",
        "-i", video_file,
        "-i", voice_file,
        "-stream_loop", "-1",
        "-i", music_file,
        "-filter_complex",
        (
            video_filter
            + "[1:a]volume=1.0[voice];"
            "[2:a]volume=0.12[music];"
            "[voice][music]amix=inputs=2:"
            "duration=longest:dropout_transition=2[audio]"
        ),
        "-map", "[video]",
        "-map", "[audio]",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        output_file
    ]

    subprocess.run(
        command,
        check=True,
        capture_output=True,
        text=True
    )

    return output_file


if __name__ == "__main__":
    print("ReelsPilot Audio Mixer ready.")
