from difflib import SequenceMatcher


def similarity(first, second):
    return SequenceMatcher(None, first.lower(), second.lower()).ratio()


def select_best_topic(ideas, previous_topics=None):
    previous_topics = previous_topics or []
    if not ideas:
        raise ValueError("No educational content ideas available.")

    ranked = []
    for idea in ideas:
        topic = str(idea.get("topic", "")).strip()
        if not topic:
            continue

        duplicate = any(
            similarity(topic, str(old_topic)) >= 0.75
            for old_topic in previous_topics if old_topic
        )
        if duplicate:
            continue

        score = 0
        category = str(idea.get("category", "")).lower()
        evidence_type = str(idea.get("evidence_type", "")).lower()

        if idea.get("source_title") and idea.get("source_author"):
            score += 35
        if idea.get("evidence_note"):
            score += 25
        if idea.get("lesson"):
            score += 20
        if idea.get("hook"):
            score += 15
        if category in {"psychology", "experiment", "book_summary", "life_skill"}:
            score += 5
        if evidence_type == "research" and idea.get("source_doi"):
            score += 10

        ranked.append({**idea, "score": score})

    if not ranked:
        raise RuntimeError("All generated educational topics were duplicates.")

    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[0]


if __name__ == "__main__":
    print("ReelsPilot educational topic selector ready.")
