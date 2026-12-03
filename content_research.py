import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

IST = ZoneInfo("Asia/Kolkata")
NVIDIA_API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_MODEL = os.getenv(
    "NVIDIA_MODEL",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning"
)

PRODUCT_CATEGORIES = [
    "Useful gadgets",
    "Smartphone accessories",
    "Budget electronics",
    "Smart home products",
    "Innovative inventions",
    "Technology discoveries",
]


def extract_json(content):
    content = content.strip()

    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    start = content.find("{")
    end = content.rfind("}")

    if start == -1 or end == -1:
        raise RuntimeError("NVIDIA did not return a JSON object.")

    return json.loads(content[start:end + 1])


def generate_content_ideas():
    api_key = os.getenv("NVIDIA_API_KEY")

    if not api_key:
        raise RuntimeError("NVIDIA_API_KEY is missing.")

    prompt = f"""
You are a product discovery content researcher.

Today's date: {datetime.now(IST).date()}

Generate 10 distinct Instagram Reel ideas about real-world
products, gadgets and technology.

Categories:
{", ".join(PRODUCT_CATEGORIES)}

Requirements:
- Choose useful, interesting topics suitable for 30-60 second videos.
- Prefer identifiable products or established technology.
- Do not invent products, prices, specifications, launch dates or claims.
- If a topic's factual details are uncertain, keep the idea general.
- Avoid generic repeated topics.
- Include a strong opening hook and affiliate relevance.
- Return exactly 10 ideas when possible.

Return ONLY valid JSON in this format:
{{
  "ideas": [
    {{
      "topic": "Topic name",
      "category": "Category",
      "hook": "Opening sentence",
      "reason": "Why people may find it interesting",
      "affiliate_potential": "low, medium or high"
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
            "temperature": 0.7,
            "max_tokens": 2500,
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

    if not isinstance(ideas, list) or len(ideas) < 5:
        raise RuntimeError("NVIDIA generated too few content ideas.")

    return ideas[:10]


if __name__ == "__main__":
    ideas = generate_content_ideas()
    print(json.dumps(ideas, indent=2, ensure_ascii=False))
