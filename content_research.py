import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from json_repair import repair_json

from source_verifier import verify_source

IST = ZoneInfo("Asia/Kolkata")
NVIDIA_API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_MODEL = os.getenv(
    "NVIDIA_MODEL",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
)

CONTENT_PILLARS = [
    "Practical lessons from influential nonfiction books",
    "Evidence-based psychology and human behaviour",
    "Famous psychology and behavioural science experiments",
    "Learning, memory, focus and habit formation",
    "Communication, relationships and emotional skills",
    "Decision-making, money behaviour and critical thinking",
    "Personal growth habits supported by credible research",
]


def extract_json(content):
    content = str(content or "").strip()
    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    start = content.find("{")
    if start == -1:
        raise RuntimeError("NVIDIA did not return a JSON object.")

    content = content[start:]
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        try:
            repaired = repair_json(content, return_objects=True)
            if isinstance(repaired, dict):
                return repaired
        except Exception as error:
            raise RuntimeError(
                "NVIDIA returned malformed or incomplete JSON; automatic repair failed."
            ) from error
        raise RuntimeError(
            "NVIDIA returned malformed or incomplete JSON; no valid object could be recovered."
        )


def generate_content_ideas():
    api_key = os.getenv("NVIDIA_API_KEY")

    if not api_key:
        raise RuntimeError("NVIDIA_API_KEY is missing.")

    prompt = f"""
You are the research editor for a short-form educational channel.
Today's date: {datetime.now(IST).date()}

Generate 6 distinct, genuinely useful Instagram Reel ideas. The channel
teaches one valuable idea in 60 seconds.

Content pillars:
{", ".join(CONTENT_PILLARS)}

Mix book lessons, psychology, documented experiments and practical life skills.
Prioritise ideas that can be explained accurately in 45-60 seconds.

EVIDENCE RULES:
- Every idea must name at least one real, identifiable source.
- For research, provide the actual paper/study title, author(s), year, and DOI
  when known. Never invent a DOI, author, result, sample size or experiment.
- For books, provide the exact book title, author and publication year.
- Separate what a study found from what it does NOT prove.
- Avoid pop-psychology myths, exaggerated conclusions and universal claims.
- If you are unsure about a reference, do not use it; choose another topic.
- Do not create fake quotations. Book lessons must be paraphrased in original words.
- No medical diagnosis or treatment advice.
- Avoid repeating the same idea with different wording.

Return ONLY valid JSON:
{{
  "ideas": [
    {{
      "topic": "Clear topic",
      "category": "book_summary, psychology, experiment, or life_skill",
      "hook": "A compelling but accurate opening line",
      "lesson": "The one useful takeaway",
      "evidence_type": "research or book",
      "source_title": "Exact study or book title",
      "source_author": "Author or authors",
      "source_year": 2020,
      "source_doi": "DOI if known, otherwise empty string",
      "source_url": "Stable source URL if known, otherwise empty string",
      "evidence_note": "What this source actually supports, cautiously stated"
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
            "temperature": 0.5,
            "max_tokens": 5000,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        timeout=120,
    )
    response.raise_for_status()

    message = response.json()["choices"][0]["message"]
    content = message.get("content")
    if not content:
        raise RuntimeError(
            f"NVIDIA returned empty content. Finish reason: {response.json()['choices'][0].get('finish_reason')}"
        )

    data = extract_json(content)
    ideas = data.get("ideas", [])

    if not isinstance(ideas, list) or len(ideas) < 3:
        raise RuntimeError("NVIDIA generated fewer than 3 educational ideas.")

    required = (
        "topic", "category", "hook", "lesson", "evidence_type",
        "source_title", "source_author", "evidence_note"
    )
    cleaned = []
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        if not all(str(idea.get(key, "")).strip() for key in required):
            continue
        idea["source_year"] = idea.get("source_year", "")
        idea["source_doi"] = str(idea.get("source_doi", "")).strip()
        idea["source_url"] = str(idea.get("source_url", "")).strip()
        cleaned.append(idea)

    verified = []
    for idea in cleaned:
        result = verify_source(idea)
        if not result:
            print("Skipping unverified source:", idea.get("source_title", "unknown"))
            continue

        idea.update(result)
        verified.append(idea)
        print("Verified source:", idea["verified_source_title"])

    if not verified:
        raise RuntimeError(
            "No educational ideas had independently verified sources. "
            "No unsupported Reel will be generated."
        )

    return verified[:10]


if __name__ == "__main__":
    print(json.dumps(generate_content_ideas(), indent=2, ensure_ascii=False))
