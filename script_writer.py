
import os
import json
import requests


def generate_video_script(selected_topic):
    api_key = os.getenv("OPENROUTER_API_KEY")

    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is missing.")

    prompt = f"""
Create an engaging Instagram Reel script.

Topic: {selected_topic['topic']}
Category: {selected_topic['category']}
Opening hook: {selected_topic['hook']}

Requirements:
- Total duration: 30-60 seconds.
- 6 to 8 short visual scenes.
- Engaging opening in the first 3 seconds.
- Explain real product features and practical benefits.
- Do not invent specifications, prices or claims.
- Use natural conversational English.
- End with a follow or engagement call to action.
- Include visual directions for every scene.
- Include music mood and genre.

Return ONLY valid JSON:
{{
  "title": "Video title",
  "duration_seconds": 45,
  "genre": "technology",
  "music_mood": "energetic and futuristic",
  "scenes": [
    {{
      "duration": 6,
      "narration": "Voiceover text",
      "visual_prompt": "Detailed visual description",
      "on_screen_text": "Short caption"
    }}
  ]
}}
"""

    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        json={
            "model": os.getenv(
                "OPENROUTER_MODEL",
                "openai/gpt-oss-20b:free"
            ),
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.7
        },
        timeout=120
    )

    response.raise_for_status()

    content = response.json()["choices"][0]["message"]["content"]
    content = content.strip()

    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0]

    script = json.loads(content)

    scenes = script.get("scenes", [])

    if not 6 <= len(scenes) <= 8:
        raise RuntimeError("Script must contain 6-8 scenes.")

    duration = sum(
        int(scene["duration"])
        for scene in scenes
    )

    if not 30 <= duration <= 60:
        raise RuntimeError(
            f"Script duration must be 30-60 seconds. Got {duration}."
        )

    script["duration_seconds"] = duration

    return script


if __name__ == "__main__":
    print("ReelsPilot AI Scriptwriter ready.")
