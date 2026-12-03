
import subprocess
from pathlib import Path


def create_subtitle_file(script, output_file="generated_scenes/subtitles.srt"):
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    current_time = 0
    subtitle_number = 1
    entries = []

    for scene in script["scenes"]:
        narration = scene.get("narration", "").strip()
        duration = float(scene["duration"])

        if narration:
            start = current_time
            end = current_time + duration

            entries.append(
                f"{subtitle_number}\n"
                f"{format_time(start)} --> {format_time(end)}\n"
                f"{narration}\n"
            )

            subtitle_number += 1

        current_time += duration

    output_path.write_text(
        "\n".join(entries),
        encoding="utf-8"
    )

    return str(output_path)


def format_time(seconds):
    milliseconds = int(round(seconds * 1000))
    hours = milliseconds // 3600000
    minutes = (milliseconds % 3600000) // 60000
    seconds_part = (milliseconds % 60000) // 1000
    milliseconds_part = milliseconds % 1000

    return (
        f"{hours:02}:{minutes:02}:"
        f"{seconds_part:02},{milliseconds_part:03}"
    )


def burn_subtitles(video_file, subtitle_file, output_file):
    subtitle_path = Path(subtitle_file).resolve().as_posix()
    subtitle_path = subtitle_path.replace(":", r"\:").replace("'", r"\'")

    command = [
        "ffmpeg", "-y",
        "-i", video_file,
        "-vf",
        f"subtitles='{subtitle_path}':"
        "force_style='FontName=DejaVu Sans,"
        "FontSize=18,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H00000000,Outline=2,"
        "Alignment=2,MarginV=120'",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "copy",
        "-movflags", "+faststart",
        output_file
    ]

    subprocess.run(command, check=True, capture_output=True, text=True)

    return output_file


if __name__ == "__main__":
    print("ReelsPilot Subtitle Generator ready.")
