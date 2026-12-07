
import json
import logging

from content_research import generate_content_ideas
from topic_selector import select_best_topic
from database import get_all_reels

logging.basicConfig(level=logging.INFO)


def run_daily_content(user_brief=None, category=None):
    logging.info("Starting daily AI content research.")

    # Research 10 fresh ideas.
    ideas = generate_content_ideas(user_brief=user_brief, category=category)

    logging.info("Generated %s content ideas.", len(ideas))

    # Read previous topics from the existing queue.
    reels = get_all_reels()

    previous_topics = [
        reel.get("topic") or reel.get("caption", "")
        for reel in reels
        if reel.get("status") == "published"
    ]

    # Select the best available topic.
    selected = select_best_topic(
        ideas,
        previous_topics
    )

    logging.info("Selected topic: %s", selected["topic"])

    print("\nSELECTED DAILY CONTENT")
    print(json.dumps(
        selected,
        indent=2,
        ensure_ascii=False
    ))

    return selected


if __name__ == "__main__":
    run_daily_content()
