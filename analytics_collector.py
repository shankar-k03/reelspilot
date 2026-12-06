"""Read-only analytics collector for ReelsPilot.

This module is deliberately separate from publishing. It never creates or publishes
content. It is safe to run before credentials are configured: it exits with a clear
message and does not modify the publishing queue.
"""
import logging
import os
from datetime import datetime, timedelta, timezone

import requests
from supabase import create_client

logger = logging.getLogger("reelspilot.analytics")
GRAPH_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"
YOUTUBE_ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"


def _supabase():
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    if not url or not key:
        raise RuntimeError("Supabase credentials are not configured.")
    return create_client(url, key)


def _get_json(url, *, params, headers=None):
    response = requests.get(url, params=params, headers=headers, timeout=30)
    try:
        payload = response.json()
    except ValueError:
        payload = {"message": response.text[:500]}
    if not response.ok:
        error = payload.get("error", payload)
        raise RuntimeError(f"Analytics API HTTP {response.status_code}: {error}")
    return payload


def collect_instagram_metrics(reel):
    token = os.getenv("INSTAGRAM_ACCESS_TOKEN", "").strip()
    media_id = str(reel.get("instagram_media_id") or "").strip()
    if not token or not media_id:
        return None
    # Request metrics commonly available for published Reels. Meta may reject
    # metrics unavailable to a particular account/API version; that is recorded
    # as a per-platform collection error, not a publishing failure.
    payload = _get_json(
        f"{GRAPH_BASE}/{media_id}/insights",
        params={
            "metric": "views,reach,likes,comments,shares,saved",
            "access_token": token,
        },
    )
    values = {}
    for item in payload.get("data", []):
        name = item.get("name")
        raw = item.get("values") or []
        if name and raw:
            values[f"instagram_{name}"] = raw[0].get("value")
    return values


def collect_youtube_metrics(reel):
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    video_id = str(reel.get("youtube_video_id") or "").strip()
    if not all((refresh_token, client_id, client_secret, video_id)):
        return None

    # Refresh token must have been authorized with yt-analytics.readonly.
    token_response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    try:
        token_data = token_response.json()
    except ValueError:
        token_data = {"error_description": token_response.text[:500]}
    if not token_response.ok or not token_data.get("access_token"):
        raise RuntimeError(f"YouTube token refresh failed: {token_data}")
    report = _get_json(
        YOUTUBE_ANALYTICS_URL,
        params={
            "ids": "channel==MINE",
            "startDate": "2000-01-01",
            "endDate": datetime.now(timezone.utc).date().isoformat(),
            "metrics": "views,likes,comments,shares",
            "filters": f"video=={video_id}",
        },
        headers={"Authorization": f"Bearer {token_data['access_token']}"},
    )
    rows = report.get("rows") or []
    if not rows:
        return {}
    headers = [column["name"] for column in report.get("columnHeaders", [])]
    return {f"youtube_{name}": value for name, value in zip(headers, rows[0])}


def collect_all():
    db = _supabase()
    tenant_id = os.getenv("REELSPILOT_USER_ID", "").strip()
    queue_query = (
        db.table("reelspilot_queue")
        .select("id,user_id,status,instagram_media_id,youtube_status,youtube_video_id")
    )
    if tenant_id:
        queue_query = queue_query.eq("user_id", tenant_id)
    else:
        queue_query = queue_query.is_("user_id", "null")
    reels = queue_query.execute().data or []
    analytics_query = db.table("reelspilot_analytics").select("reel_id,collected_at")
    if tenant_id:
        analytics_query = analytics_query.eq("user_id", tenant_id)
    else:
        analytics_query = analytics_query.is_("user_id", "null")
    previous = analytics_query.execute().data or []
    recent_cutoff = datetime.now(timezone.utc) - timedelta(hours=6)
    last_collected = {
        row["reel_id"]: datetime.fromisoformat(row["collected_at"].replace("Z", "+00:00"))
        for row in previous if row.get("collected_at")
    }
    updated = 0
    for reel in reels:
        if reel.get("status") != "published" and reel.get("youtube_status") != "published":
            continue
        if last_collected.get(reel["id"], datetime.min.replace(tzinfo=timezone.utc)) > recent_cutoff:
            continue
        record = {
            "reel_id": reel["id"],
            "collected_at": datetime.now(timezone.utc).isoformat(),
        }
        if tenant_id:
            record["user_id"] = tenant_id
        errors = []
        try:
            instagram = collect_instagram_metrics(reel)
            if instagram:
                record.update(instagram)
        except Exception as exc:
            errors.append(f"instagram: {exc}")
        try:
            youtube = collect_youtube_metrics(reel)
            if youtube:
                record.update(youtube)
        except Exception as exc:
            errors.append(f"youtube: {exc}")
        record["collection_error"] = " | ".join(errors) if errors else None
        # Do not create empty metric rows when neither platform has data.
        has_metrics = any(key not in {"reel_id", "user_id", "collected_at", "collection_error"} for key in record)
        if has_metrics or errors:
            conflict_target = "user_id,reel_id" if tenant_id else "reel_id"
            db.table("reelspilot_analytics").upsert(record, on_conflict=conflict_target).execute()
            updated += 1
    logger.info("Analytics collection finished; %s record(s) upserted.", updated)
    return updated


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
    try:
        collect_all()
    except Exception as exc:
        logger.error("Analytics collection skipped/failed: %s", exc)
        raise
