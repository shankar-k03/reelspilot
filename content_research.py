
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

IST = ZoneInfo("Asia/Kolkata")

PRODUCT_CATEGORIES = [
    "Useful gadgets",
    "Smartphone accessories",
    "Budget electronics",
    "Smart home products",
    "Innovative inventions",
    "Technology discoveries",
]


def generate_content_ideas():
    api_key = os.getenv("OPENROUTER_API_KEY")

    if not api_key:
        raise RuntimeError("OPENROUTER_API_KEY is missing.")

    prompt = f"""
You are a product discovery content researcher.

Today's date: {datetime.now(IST).date()}

Generate 10 unique Instagram Reel ideas about real
products, gadgets and technology.

Categories:
{", ".join(PRODUCT_CATEGORIES)}

Requirements:
- Interesting and useful topics.
- Suitable for 30-60 second videos.
- Avoid fictional products and unsupported claims.
- Avoid generic repeated topics.
- Include a strong video hook.
- Include potential affiliate relevance.
- Do not invent prices or product specifications.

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
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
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
            "temperature": 0.8,
        },
        timeout=90,
    )

    response.raise_for_status()

    content = response.json()["choices"][0]["message"]["content"]

    content = content.strip()

    if content.startswith("```"):
        content = content.split("\n", 1)[1].rsplit("```", 1)[0]

    data = json.loads(content)

    ideas = data.get("ideas", [])

    if len(ideas) < 5:
        raise RuntimeError("AI generated too few content ideas.")

    return ideas[:10]


if __name__ == "__main__":
    ideas = generate_content_ideas()

    print(json.dumps(ideas, indent=2, ensure_ascii=False))
