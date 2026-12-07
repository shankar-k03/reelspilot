
import os
from urllib.parse import urljoin
from supabase import create_client

BUCKET_NAME = "reels-queue"
SIGNED_URL_EXPIRY = 86400  # 24 hours


def get_supabase():
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()

    if not url or not key:
        raise RuntimeError(
            "Supabase credentials are missing."
        )

    return create_client(url, key)


def get_video_url(filename, storage_path=None):
    path = storage_path or filename
    parts = path.split("/") if isinstance(path, str) else []
    if not parts or any(part in ("", ".", "..") for part in parts) or chr(92) in path:
        raise ValueError("Invalid video storage path.")
    tenant_id = os.getenv("REELSPILOT_USER_ID", "").strip()
    if tenant_id and (len(parts) != 2 or parts[0] != tenant_id):
        raise ValueError("Video storage path does not belong to the active workspace.")
    if not tenant_id and len(parts) != 1:
        raise ValueError("Legacy publisher cannot access tenant video paths.")

    client = get_supabase()

    result = (
        client.storage
        .from_(BUCKET_NAME)
        .create_signed_url(
            path,
            SIGNED_URL_EXPIRY
        )
    )

    signed_url = (
        result.get("signedURL")
        or result.get("signedUrl")
    )

    if not signed_url:
        # Avoid logging the provider response because it may contain signed URLs.
        error = result.get("error") or result.get("message") or "Unknown storage error"
        detail = error if isinstance(error, str) else "provider error"
        raise RuntimeError(f"Could not create signed URL: {detail}")

    # Convert relative signed URLs into full HTTPS URLs.
    if signed_url.startswith("/"):
        supabase_url = os.getenv("SUPABASE_URL").strip()
        signed_url = urljoin(
            supabase_url.rstrip("/") + "/",
            signed_url.lstrip("/")
        )

    if not signed_url.startswith("https://"):
        raise RuntimeError(
            "Supabase did not return a valid HTTPS signed URL."
        )

    return signed_url


if __name__ == "__main__":
    print("ReelsPilot private storage uploader is ready.")
