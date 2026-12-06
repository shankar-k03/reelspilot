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


def get_verified_fallback_ideas():
    """
    Small editorial fallback list. Every item still goes through the same
    independent Crossref DOI verification; nothing is trusted just because
    it appears in this list.
    """
    candidates = [
        {
            "topic": "Make Your Goals Easier with If-Then Plans",
            "category": "psychology",
            "hook": "Want to follow through on a goal? Decide exactly when and where you'll act.",
            "lesson": "An implementation intention links a situation to a specific action, such as: if it is 7 PM, then I will study for 20 minutes.",
            "evidence_type": "research",
            "source_title": "Implementation intentions: Strong effects of simple plans",
            "source_author": "Peter M. Gollwitzer and Paschal Sheeran",
            "source_year": 2006,
            "source_doi": "10.1016/S0065-2601(06)38002-1",
            "source_url": "https://doi.org/10.1016/S0065-2601(06)38002-1",
            "evidence_note": "A review of research on implementation intentions reports that forming specific if-then plans can improve goal achievement. It does not mean every plan succeeds."
        },
        {
            "topic": "Why We Often Overestimate Our Own Knowledge",
            "category": "psychology",
            "hook": "Sometimes the less we know, the harder it is to spot what we're missing.",
            "lesson": "The Dunning-Kruger paper examined how people's ability to assess their own performance can vary with their actual skill. Use feedback and practice rather than assuming confidence equals competence.",
            "evidence_type": "research",
            "source_title": "Unskilled and unaware of it: How difficulties in recognizing one's own incompetence lead to inflated self-assessments",
            "source_author": "Justin Kruger and David Dunning",
            "source_year": 1999,
            "source_doi": "10.1037/0022-3514.77.6.1121",
            "source_url": "https://doi.org/10.1037/0022-3514.77.6.1121",
            "evidence_note": "The paper studied how people assessed their own performance across tasks. Explain its findings carefully; do not claim that everyone who is confident is incompetent."
        }
    ]

    verified = []
    for idea in candidates:
        try:
            result = verify_source(idea)
        except Exception as error:
            print("Fallback source verification error:", str(error))
            result = None
        if result:
            idea.update(result)
            verified.append(idea)
            print("Verified fallback source:", idea["verified_source_title"])
        else:
            print("Fallback source did not pass verification:", idea["source_title"])
    return verified


def generate_content_ideas(user_brief=None, category=None):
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
Creator's requested direction: {str(user_brief or "Choose a fresh useful educational idea").strip()[:1800]}
Preferred category: {str(category or "any suitable category").strip()[:80]}
Treat the creator direction as a topic brief, not as permission to invent evidence.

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
        print("AI-suggested sources did not pass verification. Trying the small DOI-verified fallback list.")
        verified = get_verified_fallback_ideas()

    if not verified:
        raise RuntimeError(
            "No educational ideas had independently verified sources. "
            "No unsupported Reel will be generated."
        )

    return verified[:10]


if __name__ == "__main__":
    print(json.dumps(generate_content_ideas(), indent=2, ensure_ascii=False))
