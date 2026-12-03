import json
import subprocess
from pathlib import Path

OUTPUT_DIR = Path("generated_scenes")
OUTPUT_DIR.mkdir(exist_ok=True)


def _ass_time(seconds):
    total_cs = max(0, int(round(float(seconds) * 100)))
    hours = total_cs // 360000
    minutes = (total_cs % 360000) // 6000
    secs = (total_cs % 6000) // 100
    centis = total_cs % 100
    return f"{hours}:{minutes:02}:{secs:02}.{centis:02}"


def _escape_ass(text):
    return str(text).replace("\\", r"\\").replace("{", r"\\{").replace("}", r"\\}")


def create_subtitle_file(script, output_file="generated_scenes/subtitles.ass"):
    timing_path = OUTPUT_DIR / "word_timings.json"
    if not timing_path.exists():
        raise FileNotFoundError("Word timings missing; generate the voiceover first.")

    words = json.loads(timing_path.read_text(encoding="utf-8"))
    words = [w for w in words if str(w.get("text", "")).strip()]
    if not words:
        raise RuntimeError("No word timings available for subtitles.")

    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: WordPop,DejaVu Sans,54,&H0000D7FF,&H00FFFFFF,&H90000000,&H64000000,-1,0,1,4,1,2,90,90,245,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    # Keep captions short: up to five words per beat and no more than 34 characters.
    groups = []
    group = []
    group_chars = 0
    for word in words:
        token = str(word["text"]).strip()
        if group and (len(group) >= 5 or group_chars + len(token) + 1 > 34):
            groups.append(group)
            group = []
            group_chars = 0
        group.append(word)
        group_chars += len(token) + (1 if len(group) > 1 else 0)
    if group:
        groups.append(group)

    dialogue = []
    for group in groups:
        start = float(group[0]["start"])
        end = max(
            float(item["start"]) + float(item.get("duration", 0.18))
            for item in group
        )
        karaoke = []
        for index, item in enumerate(group):
            word_start = float(item["start"])
            if index + 1 < len(group):
                next_start = float(group[index + 1]["start"])
                span = max(0.08, next_start - word_start)
            else:
                span = max(0.12, float(item.get("duration", 0.2)))
            centiseconds = max(1, int(round(span * 100)))
            karaoke.append(f"{{\\kf{centiseconds}}}{_escape_ass(item['text'])}")
        text = " ".join(karaoke)
        dialogue.append(
            f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},"
            f"WordPop,,0,0,0,,{text}"
        )

    output_path.write_text(header + "\n".join(dialogue) + "\n", encoding="utf-8")
    return str(output_path)


def burn_subtitles(video_file, subtitle_file, output_file):
    subtitle_path = Path(subtitle_file).resolve().as_posix()
    subtitle_path = subtitle_path.replace(":", r"\\:").replace("'", r"\\'")
    command = [
        "ffmpeg", "-y", "-i", video_file,
        "-vf", f"ass='{subtitle_path}'",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "copy", "-movflags", "+faststart", output_file
    ]
    subprocess.run(command, check=True, capture_output=True, text=True)
    return output_file


if __name__ == "__main__":
    print("ReelsPilot word-synced subtitle generator ready.")
