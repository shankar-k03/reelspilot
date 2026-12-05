import logging
import os
import tempfile

import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.auth.transport.requests import Request

logger = logging.getLogger(__name__)

YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube.upload"


class YouTubeUploadUncertain(RuntimeError):
    """Raised when the upload request began but its final outcome is unknown."""


def get_youtube_service():
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()

    missing = [
        name for name, value in (
            ("YOUTUBE_CLIENT_ID", client_id),
            ("YOUTUBE_CLIENT_SECRET", client_secret),
            ("YOUTUBE_REFRESH_TOKEN", refresh_token),
        ) if not value
    ]
    if missing:
        raise RuntimeError(
            "Missing YouTube credentials: " + ", ".join(missing)
        )

    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=[YOUTUBE_SCOPE],
    )

    # Refresh OAuth credentials before beginning a resumable upload. An
    # expired/revoked token is an authentication failure, not an uncertain
    # publication, because no video upload request has started yet.
    credentials.refresh(Request())

    return build(
        "youtube",
        "v3",
        credentials=credentials,
        cache_discovery=False,
    )


def publish_short(video_url, title, description, tags):
    if not video_url or not video_url.startswith("https://"):
        raise ValueError("A valid HTTPS video URL is required.")

    title = str(title or "ReelsPilot Educational Short").strip()[:100]
    description = str(description or "").strip()[:5000]
    tags = [str(tag).strip() for tag in (tags or []) if str(tag).strip()][:20]

    temp_path = None
    response = None

    try:
        logger.info("Downloading queued video for YouTube upload...")
        response = requests.get(
            video_url,
            stream=True,
            timeout=(30, 180),
            allow_redirects=True,
        )
        response.raise_for_status()

        with tempfile.NamedTemporaryFile(
            suffix=".mp4",
            prefix="reelspilot_",
            delete=False,
        ) as temp_file:
            temp_path = temp_file.name
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    temp_file.write(chunk)

        if os.path.getsize(temp_path) == 0:
            raise RuntimeError("Downloaded video is empty.")

        service = get_youtube_service()
        body = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags,
                "categoryId": "27",
                "defaultLanguage": "en",
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(
            temp_path,
            mimetype="video/mp4",
            chunksize=8 * 1024 * 1024,
            resumable=True,
        )

        logger.info("Uploading Short to YouTube...")
        request = service.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )

        result = None
        try:
            while result is None:
                _, result = request.next_chunk()
        except Exception as error:
            raise YouTubeUploadUncertain(
                f"YouTube upload started but confirmation failed: {error}"
            ) from error

        video_id = result.get("id")
        if not video_id:
            raise YouTubeUploadUncertain(
                f"YouTube accepted an upload response without a video ID: {result}"
            )

        logger.info("YouTube upload accepted: %s", video_id)
        return {
            "youtube_video_id": video_id,
            "youtube_url": f"https://www.youtube.com/shorts/{video_id}",
            "status": "published",
        }

    finally:
        if response is not None:
            response.close()
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
