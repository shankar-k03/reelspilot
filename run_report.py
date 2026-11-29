import logging
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

REPORT_DIR = Path("reports")


def save_report(reel_id, status, attempts, error=None):
    REPORT_DIR.mkdir(exist_ok=True)

    timestamp = datetime.now(timezone.utc).isoformat()

    report_file = REPORT_DIR / "reelspilot.log"

    with report_file.open("a", encoding="utf-8") as file:
        file.write(
            f"{timestamp} | Reel: {reel_id} | "
            f"Status: {status} | Attempts: {attempts} | "
            f"Error: {error or 'None'}\n"
        )

    logger.info("Report saved for %s.", reel_id)


if __name__ == "__main__":
    print("ReelsPilot report module ready.")
