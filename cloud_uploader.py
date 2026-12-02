
import os
from supabase import create_client

BUCKET_NAME = "reels-queue"
SIGNED_URL_EXPIRY = 86400  # 24 hours


def get_supabase():
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SECRET_KEY")

    if not url or not key:
        raise RuntimeError("Supabase credentials are missing.")

    return create_client(url, key)


def get_video_url(filename):
    if not filename or "/" in filename or "\\" in filename:
        raise ValueError("Invalid video filename.")

    client = get_supabase()

    result = (
        client.storage.from_(BUCKET_NAME)
        .create_signed_url(filename, SIGNED_URL_EXPIRY)
    )

    signed_url = result.get("signedURL") or result.get("signedUrl")

    if not signed_url:
        raise RuntimeError(f"Could not create signed URL: {result}")

    return signed_url


if __name__ == "__main__":
    print("ReelsPilot private storage uploader is ready.")
