import json
import os

import requests

NVIDIA_API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_MODEL = os.getenv(
    "NVIDIA_MODEL",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
)


def extract_json(content):
    content = content.strip()

    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    start = content.find("{")
    end = content.rfind("}")

    if start == -1 or end == -1:
        raise RuntimeError("NVIDIA did not return a JSON object.")

    return json.loads(content[start:end + 1])


def generate_video_script(selected_topic):
    api_key = os.getenv("NVIDIA_API_KEY")

    if not api_key:
        raise RuntimeError("NVIDIA_API_KEY is missing.")

    prompt = f"""
Create an engaging Instagram Reel script.

Topic: {selected_topic['topic']}
Category: {selected_topic['category']}
Opening hook: {selected_topic['hook']}

Requirements:
- Total duration: 30-60 seconds.
- Create 6 to 8 short visual scenes.
- Make the opening engaging in the first 3 seconds.
- Explain practical benefits using cautious, accurate language.
- Do not invent specifications, prices, test results or claims.
- If exact product facts are not supplied, do not make them up.
- Use natural conversational English.
- End with a follow or engagement call to action.
- Include detailed visual directions for every scene.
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
        NVIDIA_API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": NVIDIA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.6,
            "max_tokens": 3000,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        timeout=150,
    )
    response.raise_for_status()

    message = response.json()["choices"][0]["message"]
    content = message.get("content")
    if not content:
        raise RuntimeError(
            f"NVIDIA returned empty content. Finish reason: {response.json()['choices'][0].get('finish_reason')}"
        )
    script = extract_json(content)
    scenes = script.get("scenes", [])

    if not 6 <= len(scenes) <= 8:
        raise RuntimeError("Script must contain 6-8 scenes.")

    duration = sum(int(scene["duration"]) for scene in scenes)

    if not 30 <= duration <= 60:
        raise RuntimeError(
            f"Script duration must be 30-60 seconds. Got {duration}."
        )

    script["duration_seconds"] = duration
    return script


if __name__ == "__main__":
    print("ReelsPilot NVIDIA scriptwriter ready.")
