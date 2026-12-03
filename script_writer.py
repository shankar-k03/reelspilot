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
    if not selected_topic.get("source_verified"):
        raise RuntimeError("Refusing to script a Reel without a verified source.")

    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key:
        raise RuntimeError("NVIDIA_API_KEY is missing.")

    prompt = f"""
You are a careful educational documentary scriptwriter for a 60-second
animated explainer Reel. Write original narration in natural spoken English.

TOPIC: {selected_topic['topic']}
CATEGORY: {selected_topic['category']}
HOOK IDEA: {selected_topic['hook']}
CORE LESSON: {selected_topic['lesson']}
SOURCE TYPE: {selected_topic['evidence_type']}
SOURCE TITLE: {selected_topic['source_title']}
SOURCE AUTHOR: {selected_topic['source_author']}
SOURCE YEAR: {selected_topic.get('source_year', '')}
SOURCE DOI: {selected_topic.get('source_doi', '')}
SOURCE URL: {selected_topic.get('source_url', '')}
WHAT THE SOURCE SUPPORTS: {selected_topic['evidence_note']}

NON-NEGOTIABLE ACCURACY:
- Use only the source information supplied above for claims about this study/book.
- Do not invent experiment details, participant counts, percentages, dates,
  quotations, study outcomes or additional references.
- Clearly distinguish a research finding from a practical interpretation.
- Do not imply one study proves a universal rule.
- If a detail is not supplied, leave it out.
- For a book, explain a small number of ideas in your own words; do not reproduce
  passages, chapter text or distinctive copyrighted wording.
- Make the viewer learn one useful idea and one practical action.
- Avoid generic motivational filler and exaggerated clickbait.

STORY AND VISUAL STYLE:
- 6 to 8 scenes, total duration 45-60 seconds.
- First 2-3 seconds: a curiosity hook.
- Use a cohesive 2D animated educational explainer style: expressive original
  characters, illustrated environments, visual metaphors, diagrams and objects.
- Every scene must show a different visual action that directly illustrates
  the narration. Do not use generic stock-photo descriptions.
- Plan movement and character actions in each visual_prompt.
- Keep on_screen_text short (2-6 words), not full sentences.
- Narration should sound like a confident, friendly human storyteller.
- Finish with a memorable practical takeaway, not a forced follow request.

Return ONLY valid JSON:
{{
  "title": "Short title",
  "duration_seconds": 55,
  "genre": "educational psychology",
  "music_mood": "curious and thoughtful",
  "source_note": "Short plain-language source attribution",
  "source_url": "Use the supplied source URL or DOI URL; otherwise empty",
  "scenes": [
    {{
      "duration": 7,
      "narration": "Natural spoken narration.",
      "visual_prompt": "Detailed 2D animated scene, character action, setting, camera movement and visual metaphor.",
      "on_screen_text": "Short key phrase"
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
            "temperature": 0.45,
            "max_tokens": 3500,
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
    if not 45 <= duration <= 60:
        raise RuntimeError(f"Script duration must be 45-60 seconds. Got {duration}.")

    for scene in scenes:
        for key in ("narration", "visual_prompt", "on_screen_text"):
            if not str(scene.get(key, "")).strip():
                raise RuntimeError(f"Scene is missing required field: {key}")

    narration_words = sum(
        len(str(scene["narration"]).split())
        for scene in scenes
    )
    if not 90 <= narration_words <= 145:
        raise RuntimeError(
            f"Voiceover must contain 90-145 words for a 45-60 second Reel. "
            f"Got {narration_words}."
        )

    verified_title = selected_topic.get(
        "verified_source_title", selected_topic["source_title"]
    )
    verified_year = selected_topic.get(
        "verified_source_year"
    ) or selected_topic.get("source_year", "")
    script["source_note"] = (
        f"{verified_title} — {selected_topic['source_author']}"
        + (f" ({verified_year})" if verified_year else "")
    )
    script["source_url"] = selected_topic.get("source_url", "")
    script["duration_seconds"] = duration
    return script


if __name__ == "__main__":
    print("ReelsPilot educational scriptwriter ready.")
