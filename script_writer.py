import json
import os

import requests
from json_repair import repair_json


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
    candidate = content[start:end + 1]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        repaired = repair_json(candidate, return_objects=True)
        if not isinstance(repaired, dict):
            raise RuntimeError("NVIDIA returned malformed script JSON; repair did not produce an object.")
        return repaired


def request_script(api_key, prompt):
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
    data = response.json()
    message = data["choices"][0]["message"]
    content = message.get("content")
    if not content:
        raise RuntimeError(
            f"NVIDIA returned empty content. Finish reason: {data['choices'][0].get('finish_reason')}"
        )
    return extract_json(content)


def generate_video_script(selected_topic, style="cinematic", language="English"):
    if not selected_topic.get("source_verified"):
        raise RuntimeError("Refusing to script a Reel without a verified source.")

    api_key = os.getenv("NVIDIA_API_KEY")
    if not api_key:
        raise RuntimeError("NVIDIA_API_KEY is missing.")

    prompt = f"""
You are a careful educational visual storyteller for a 60-second
{str(style or "cinematic").strip()} educational explainer Reel. Write original narration in natural spoken {str(language or "English").strip()}.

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

CINEMATIC VISUAL STORY STYLE:
- 6 to 8 scenes, total duration 45-60 seconds.
- First 2-3 seconds: open in the middle of an interesting situation.
- Write a miniature live-action-style visual story, not a slideshow.
- Do not use a cartoon protagonist, mascot, animated human character or recurring illustrated person.
- Show realistic environments, real objects and believable human actions only when useful.
- Story progression: setup, problem, discovery, attempt, result and takeaway.
- Each visual_prompt describes setting, physical action, facial emotion, prop,
  camera framing and transition into the next scene.
- Premium photorealistic cinematic imagery, natural materials, realistic lighting,
  varied camera framing, subtle visual metaphors and vertical 9:16 composition.
- Avoid cartoon art, flat illustrations, generic posters and text inside images.
- Keep on_screen_text short (2-5 words).
- Narration should be natural, friendly and slightly relaxed, with clear pauses.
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
      "visual_prompt": "Photorealistic cinematic scene showing realistic setting, action, props, camera framing, lighting and transition.",
      "on_screen_text": "Short key phrase"
    }}
  ]
}}
"""

    script = request_script(api_key, prompt)
    scenes = script.get("scenes", [])

    def script_metrics(candidate):
        candidate_scenes = candidate.get("scenes", [])
        scene_duration = sum(int(scene.get("duration", 0)) for scene in candidate_scenes)
        word_count = sum(
            len(str(scene.get("narration", "")).split())
            for scene in candidate_scenes
        )
        return candidate_scenes, scene_duration, word_count

    scenes, duration, narration_words = script_metrics(script)

    # Give the model one automatic correction attempt instead of failing the workflow
    # when its first draft misses the Reel's duration or narration length.
    if (
        not 6 <= len(scenes) <= 8
        or not 45 <= duration <= 60
        or not 90 <= narration_words <= 145
    ):
        correction_prompt = f"""
Revise this educational Reel script to satisfy every measurable requirement.
Keep the same topic, source, accurate claims, and useful takeaway. Do not add
unsupported facts or invented research details.

The previous draft failed validation:
- Scene count: {len(scenes)} (required 6-8)
- Total scene duration: {duration} seconds (required 45-60)
- Narration word count: {narration_words} (required 90-145)

Return a complete corrected JSON script, not an explanation.
Requirements:
- Exactly 6 to 8 scenes.
- Scene durations must be whole seconds and add up to 50-55 seconds.
- Total narration must contain 100-125 spoken words.
- Every scene needs narration, visual_prompt, and on_screen_text.
- Use photorealistic cinematic scenes only; no cartoons, mascots or illustrated characters.
- Preserve the supplied source and do not invent evidence.

Original source and topic:
{json.dumps(selected_topic, ensure_ascii=False)}

Draft to correct:
{json.dumps(script, ensure_ascii=False)}

Use this JSON structure:
{{
  "title": "Short title",
  "duration_seconds": 52,
  "genre": "educational psychology",
  "music_mood": "curious and thoughtful",
  "source_note": "Source attribution",
  "source_url": "",
  "scenes": [
    {{
      "duration": 7,
      "narration": "Natural spoken narration.",
      "visual_prompt": "Detailed photorealistic cinematic scene with believable real-world action.",
      "on_screen_text": "Short key phrase"
    }}
  ]
}}
"""
        script = request_script(api_key, correction_prompt)
        scenes, duration, narration_words = script_metrics(script)

    # Repair invalid scene structure separately. Some model responses keep
    # returning five scenes even after the combined correction request.
    if not 6 <= len(scenes) <= 8:
        structure_repair_prompt = f"""
Rebuild the scene list for this Reel. The previous answer had {len(scenes)}
scenes, but the required count is exactly 7.
Return a COMPLETE valid JSON script with exactly 7 scenes.
Keep the same verified topic, source, factual meaning and practical takeaway.
Do not invent research facts, statistics, quotations or experiment details.
Each scene must contain duration, narration, visual_prompt and on_screen_text.
Durations must be whole seconds and total 50-55 seconds.
Combined narration must be 100-115 spoken words, with about 14-17 words
per scene. Visuals must be photorealistic live-action cinematic scenes.
Do not omit or merge scenes. Return JSON only, with no markdown.

Verified topic and source:
{json.dumps(selected_topic, ensure_ascii=False)}

Draft to rebuild:
{json.dumps(script, ensure_ascii=False)}

JSON shape:
{{
  "title": "Short title",
  "duration_seconds": 52,
  "genre": "educational psychology",
  "music_mood": "curious and thoughtful",
  "source_note": "Source attribution",
  "source_url": "",
  "scenes": [
    {{
      "duration": 7,
      "narration": "14 to 17 spoken words for this scene.",
      "visual_prompt": "Detailed photorealistic cinematic scene with believable real-world action.",
      "on_screen_text": "Short key phrase"
    }}
  ]
}}
"""
        script = request_script(api_key, structure_repair_prompt)
        scenes, duration, narration_words = script_metrics(script)

    # Retry narration repair up to three times. A single retry was not
    # reliable: the model sometimes returned another short draft (e.g. 74 words).
    # Each attempt raises the minimum per-scene target and is revalidated locally.
    narration_repair_attempts = 0
    while (
        6 <= len(scenes) <= 8
        and not 90 <= narration_words <= 145
        and narration_repair_attempts < 3
    ):
        narration_repair_attempts += 1
        target_per_scene = 18
        narration_repair_prompt = f"""
Rewrite ONLY the narration fields in this complete Reel JSON.
The previous narration had {narration_words} words and FAILED. This attempt
MUST be substantially longer. Do not return a shortened or similarly sized draft.

STRICT WORD COUNT:
- Write 18-20 spoken words in EACH of the {len(scenes)} scenes.
- Total narration MUST be 110-135 words. Aim for 120-125 words.
- Check the total by counting the words before returning the JSON.
- Expand explanations with clear context, a concrete everyday example, and
  a practical action. Do not add facts, statistics, quotations, experiments,
  or claims beyond the supplied source and topic.
- Preserve the same topic, source, scene order, visual prompts, and on-screen text.
- Do not shorten narration to fit scene duration. Voiceover runs over the video.
- Return every scene and all original fields as valid JSON only.

Verified topic and source:
{json.dumps(selected_topic, ensure_ascii=False)}

Current script:
{json.dumps(script, ensure_ascii=False)}
"""
        script = request_script(api_key, narration_repair_prompt)
        scenes, duration, narration_words = script_metrics(script)
        print(
            f"Narration repair attempt {narration_repair_attempts}: "
            f"{narration_words} words."
        )

    # Normalize modest timing drift locally. The model can return a valid
    # narration and scene list whose visual timings add up to only 38-44 sec.
    # Distribute the missing seconds across scenes rather than failing the run
    # or stretching only the final shot.
    if 6 <= len(scenes) <= 8 and 30 <= duration < 45:
        seconds_to_add = 45 - duration
        for index in range(seconds_to_add):
            scene_index = index % len(scenes)
            scenes[scene_index]["duration"] = int(
                scenes[scene_index].get("duration", 0)
            ) + 1
        duration = sum(int(scene.get("duration", 0)) for scene in scenes)
        script["scenes"] = scenes
        logging_message = (
            f"Adjusted scene timing from {duration - seconds_to_add} "
            f"to {duration} seconds to meet the minimum Reel duration."
        )
        print(logging_message)
    elif 6 <= len(scenes) <= 8 and 60 < duration <= 65:
        seconds_to_remove = duration - 60
        for index in range(seconds_to_remove):
            scene_index = len(scenes) - 1 - (index % len(scenes))
            current = int(scenes[scene_index].get("duration", 0))
            if current > 3:
                scenes[scene_index]["duration"] = current - 1
        duration = sum(int(scene.get("duration", 0)) for scene in scenes)
        script["scenes"] = scenes

    # Never pad a short script with generic narration unrelated to its topic.
    # The model gets one correction attempt above; if it still misses the target,
    # fail this generation rather than publish filler or unsupported advice.

    if not 6 <= len(scenes) <= 8:
        raise RuntimeError(f"Script must contain 6-8 scenes. Got {len(scenes)}.")
    if not 45 <= duration <= 60:
        raise RuntimeError(f"Script duration must be 45-60 seconds after correction. Got {duration}.")
    if not 90 <= narration_words <= 145:
        raise RuntimeError(
            f"Voiceover must contain 90-145 words after correction. Got {narration_words}."
        )

    for scene_number, scene in enumerate(scenes, start=1):
        try:
            scene_duration = float(scene.get("duration", 0))
        except (TypeError, ValueError):
            raise RuntimeError(f"Scene {scene_number} has an invalid duration.")
        if scene_duration <= 0:
            raise RuntimeError(f"Scene {scene_number} must have a positive duration.")
        for key in ("narration", "visual_prompt", "on_screen_text"):
            if not str(scene.get(key, "")).strip():
                raise RuntimeError(
                    f"Scene {scene_number} is missing required field: {key}"
                )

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
