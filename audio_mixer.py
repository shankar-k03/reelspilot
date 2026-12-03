
import subprocess
from pathlib import Path


def mix_audio(video_file, voice_file, music_file, output_file):
    for file in [video_file, voice_file, music_file]:
        if not Path(file).exists():
            raise FileNotFoundError(f"Missing file: {file}")

    command = [
        "ffmpeg", "-y",
        "-i", video_file,
        "-i", voice_file,
        "-stream_loop", "-1",
        "-i", music_file,
        "-filter_complex",
        (
            "[1:a]volume=1.0[voice];"
            "[2:a]volume=0.12[music];"
            "[voice][music]amix=inputs=2:"
            "duration=first:dropout_transition=2[audio]"
        ),
        "-map", "0:v",
        "-map", "[audio]",
        "-c:v", "copy",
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
