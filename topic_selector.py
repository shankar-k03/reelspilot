
from difflib import SequenceMatcher


def similarity(first, second):
    return SequenceMatcher(
        None,
        first.lower(),
        second.lower()
    ).ratio()


def select_best_topic(ideas, previous_topics=None):
    previous_topics = previous_topics or []

    if not ideas:
        raise ValueError("No content ideas available.")

    ranked = []

    for idea in ideas:
        topic = idea.get("topic", "").strip()

        if not topic:
            continue

        # Avoid topics already published.
        duplicate = any(
            similarity(topic, old_topic) >= 0.75
            for old_topic in previous_topics
        )

        if duplicate:
            continue

        score = 0

        potential = idea.get(
            "affiliate_potential", "low"
        ).lower()

        score += {
            "high": 40,
            "medium": 25,
            "low": 10
        }.get(potential, 0)

        if idea.get("hook"):
            score += 25

        if idea.get("reason"):
            score += 15

        if idea.get("category"):
            score += 10

        ranked.append({
            "topic": topic,
            "category": idea.get("category", ""),
            "hook": idea.get("hook", ""),
            "reason": idea.get("reason", ""),
            "affiliate_potential": potential,
            "score": score
        })

    if not ranked:
        raise RuntimeError(
            "All generated topics were duplicates."
        )

    ranked.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return ranked[0]


if __name__ == "__main__":
    print("ReelsPilot Topic Selector ready.")
