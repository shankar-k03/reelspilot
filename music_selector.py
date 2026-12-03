
import random
from pathlib import Path

MUSIC_DIR = Path("music")

GENRE_KEYWORDS = {
    "technology": ["technology", "electronic", "futuristic"],
    "review": ["upbeat", "energetic", "pop"],
    "luxury": ["luxury", "cinematic", "ambient"],
    "innovation": ["futuristic", "inspiring", "electronic"],
    "comparison": ["upbeat", "corporate", "electronic"],
    "default": ["ambient", "upbeat", "technology"]
}


def select_music(script):
    genre = script.get("genre", "default").lower()
    mood = script.get("music_mood", "").lower()

    keywords = GENRE_KEYWORDS.get(
        genre,
        GENRE_KEYWORDS["default"]
    )

    keywords = keywords + mood.split()

    tracks = list(MUSIC_DIR.glob("*.mp3"))

    if not tracks:
        raise FileNotFoundError(
            "No royalty-free MP3 tracks found in the music folder."
        )

    matching = [
        track for track in tracks
        if any(word in track.stem.lower() for word in keywords)
    ]

    return str(random.choice(matching or tracks))


if __name__ == "__main__":
    print("ReelsPilot Music Selector ready.")
