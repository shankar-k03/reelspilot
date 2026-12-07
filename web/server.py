"""ReelsPilot Studio API: authenticated, multi-tenant workspace and OAuth broker."""
from __future__ import annotations

import hashlib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from supabase import create_client

logger = logging.getLogger("reelspilot.oauth")

API_VERSION = os.getenv("INSTAGRAM_API_VERSION", "v27.0")
META_GRAPH = f"https://graph.facebook.com/{API_VERSION}"
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_SECRET_KEY = os.getenv("SUPABASE_SECRET_KEY", "").strip()
PUBLIC_APP_URL = os.getenv("PUBLIC_APP_URL", "https://reelspi.netlify.app").rstrip("/")
API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "https://reelspilot-studio-api.onrender.com").rstrip("/")
ALLOWED_ORIGINS = [x.strip() for x in os.getenv("CORS_ORIGINS", PUBLIC_APP_URL).split(",") if x.strip()]

app = FastAPI(title="ReelsPilot Studio API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


def db_client():
    if not SUPABASE_URL or not SUPABASE_SECRET_KEY:
        raise HTTPException(503, "The ReelsPilot Supabase project is not configured.")
    return create_client(SUPABASE_URL, SUPABASE_SECRET_KEY)


def cipher() -> Fernet:
    key = os.getenv("OAUTH_ENCRYPTION_KEY", "").strip()
    if not key:
        raise HTTPException(503, "OAuth encryption is not configured on the server.")
    try:
        return Fernet(key.encode())
    except Exception as exc:
        raise HTTPException(503, "OAuth encryption key is invalid.") from exc


def encrypt_token(value: str | None) -> str | None:
    if not value:
        return None
    return cipher().encrypt(value.encode()).decode()


def decrypt_token(value: str | None) -> str | None:
    if not value:
        return None
    return cipher().decrypt(value.encode()).decode()


def current_user(request: Request) -> dict[str, Any]:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(401, "Sign in to continue.")
    token = header.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(401, "Your session is missing. Please sign in again.")
    try:
        result = db_client().auth.get_user(token)
        user = getattr(result, "user", None)
        if not user:
            raise ValueError("No authenticated user returned")
        return {"id": str(user.id), "email": user.email or ""}
    except Exception as exc:
        raise HTTPException(401, "Your session is invalid or expired. Please sign in again.") from exc


def check_meta_response(response: requests.Response, step: str) -> dict[str, Any]:
    """Raise a safe Meta diagnostic without logging tokens or URLs."""
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    if not response.ok:
        err = payload.get("error", {}) if isinstance(payload, dict) else {}
        message = str(err.get("message") or "Meta returned an unreadable error")[:400]
        code = err.get("code")
        subcode = err.get("error_subcode")
        error_type = str(err.get("type") or "MetaAPIError")[:80]
        raise RuntimeError(f"Meta {step} failed: HTTP {response.status_code}; type={error_type}; code={code}; subcode={subcode}; message={message}")
    return payload if isinstance(payload, dict) else {}


def safe_redirect(flag: str, value: str) -> RedirectResponse:
    from urllib.parse import quote
    return RedirectResponse(f"{PUBLIC_APP_URL}/?{flag}={quote(value, safe='')}", status_code=302)


def oauth_state(db, user_id: str, provider: str) -> str:
    db.table("reelspilot_oauth_states").delete().lt(
        "expires_at", datetime.now(timezone.utc).isoformat()
    ).execute()
    state = secrets.token_urlsafe(32)
    db.table("reelspilot_oauth_states").insert({
        "state_hash": hashlib.sha256(state.encode()).hexdigest(),
        "user_id": user_id,
        "provider": provider,
        "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
    }).execute()
    return state


def consume_oauth_state(db, state: str, provider: str) -> dict[str, Any]:
    if not state or len(state) > 256:
        raise HTTPException(400, "OAuth state is invalid.")
    digest = hashlib.sha256(state.encode()).hexdigest()
    result = db.table("reelspilot_oauth_states").select("*").eq(
        "state_hash", digest
    ).eq("provider", provider).maybe_single().execute()
    row = result.data
    if not row:
        raise HTTPException(400, "OAuth request expired or was already used. Please reconnect.")
    db.table("reelspilot_oauth_states").delete().eq("state_hash", digest).execute()
    expiry = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
    if expiry < datetime.now(timezone.utc):
        raise HTTPException(400, "OAuth request expired. Please reconnect.")
    return row


def save_connection(db, user_id: str, provider: str, account_id: str, account_name: str,
                    access_token: str, refresh_token: str | None, expires_in: int | None,
                    scopes: list[str], metadata: dict[str, Any]):
    expiry = datetime.now(timezone.utc) + timedelta(seconds=expires_in) if expires_in else None
    # One active destination per provider in each workspace. Reconnecting a
    # different channel replaces the previous encrypted credential.
    db.table("reelspilot_connections").delete().eq(
        "user_id", user_id
    ).eq("provider", provider).neq("external_account_id", account_id).execute()
    db.table("reelspilot_connections").upsert({
        "user_id": user_id,
        "provider": provider,
        "external_account_id": account_id,
        "account_name": account_name,
        "access_token_ciphertext": encrypt_token(access_token),
        "refresh_token_ciphertext": encrypt_token(refresh_token),
        "token_expires_at": expiry.isoformat() if expiry else None,
        "scopes": scopes,
        "metadata": metadata,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }, on_conflict="user_id,provider,external_account_id").execute()


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=8, max_length=2000)
    category: Literal["psychology", "book_summary", "experiment", "life_skill", "science"] = "psychology"
    style: Literal["cinematic", "documentary", "minimal"] = "cinematic"
    language: Literal["English", "Hindi", "Tamil", "Telugu"] = "English"


class ScheduleRequest(BaseModel):
    scheduled_at: datetime


class ProfileUpdate(BaseModel):
    display_name: str = Field(default="Creator", min_length=1, max_length=80)
    workspace_name: str = Field(default="My creator studio", max_length=100)
    niche: str = Field(default="", max_length=300)
    language: Literal["English", "Hindi", "Tamil", "Telugu"] = "English"
    tone: Literal["cinematic", "documentary", "energetic"] = "cinematic"
    approval_required: bool = True


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "ReelsPilot Studio API"}


@app.get("/api/profile")
def get_profile(request: Request):
    user = current_user(request)
    db = db_client()
    # Use a list response instead of maybe_single(); the latter can return
    # None in some client/server combinations when no row exists.
    response = db.table("reelspilot_profiles").select("*").eq("user_id", user["id"]).limit(1).execute()
    rows = getattr(response, "data", None) if response is not None else None
    if rows:
        return {"profile": rows[0]}
    profile = {
        "user_id": user["id"],
        "display_name": (user.get("email") or "Creator").split("@")[0],
        "workspace_name": "My creator studio",
        "language": "English",
        "tone": "cinematic",
        "approval_required": True,
    }
    saved = db.table("reelspilot_profiles").upsert(profile).execute()
    saved_rows = getattr(saved, "data", None) if saved is not None else None
    return {"profile": saved_rows[0] if saved_rows else profile}


@app.put("/api/profile")
def update_profile(payload: ProfileUpdate, request: Request):
    user = current_user(request)
    db = db_client()
    row = {"user_id": user["id"], **payload.model_dump(), "updated_at": datetime.now(timezone.utc).isoformat()}
    result = db.table("reelspilot_profiles").upsert(row).execute()
    return {"profile": (result.data or [row])[0]}


@app.get("/api/dashboard")
def dashboard(request: Request):
    user = current_user(request)
    db = db_client()
    reels = db.table("reelspilot_queue").select(
        "id,user_id,content_id,video_filename,storage_path,caption,scheduled_date,status,attempts,error,instagram_media_id,published_at,permalink,youtube_status,youtube_video_id,youtube_url,youtube_error,youtube_published_at,created_at,deleted_from_storage"
    ).eq("user_id", user["id"]).order("created_at", desc=True).limit(100).execute().data or []
    content = db.table("reelspilot_content").select(
        "id,title,prompt,category,status,created_at,scheduled_at,video_path,source_data,script"
    ).eq("user_id", user["id"]).order("created_at", desc=True).limit(100).execute().data or []
    return {"reels": reels, "content": content}


@app.post("/api/generate")
def create_generation(payload: GenerateRequest, request: Request):
    user = current_user(request)
    db = db_client()
    active_jobs = db.table("reelspilot_jobs").select("id").eq(
        "user_id", user["id"]
    ).eq("job_type", "generate").in_("status", ["queued", "running"]).limit(3).execute().data or []
    if len(active_jobs) >= 2:
        raise HTTPException(429, "You already have two videos in production. Wait for one to finish before adding another.")
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    todays = db.table("reelspilot_content").select("id").eq(
        "user_id", user["id"]
    ).gte("created_at", day_start).limit(5).execute().data or []
    if len(todays) >= 4:
        raise HTTPException(429, "Your workspace has reached the four-video daily generation limit.")
    content_result = db.table("reelspilot_content").insert({
        "user_id": user["id"],
        "title": payload.prompt[:100],
        "prompt": payload.prompt,
        "category": payload.category,
        "style": payload.style,
        "language": payload.language,
        "status": "queued",
    }).execute()
    content = content_result.data[0]
    job = db.table("reelspilot_jobs").insert({
        "user_id": user["id"],
        "content_id": content["id"],
        "job_type": "generate",
        "status": "queued",
        "payload": payload.model_dump(),
    }).execute().data[0]
    return {"content_id": content["id"], "job_id": job["id"], "status": "queued"}


@app.get("/api/analytics")
def get_analytics(request: Request):
    user = current_user(request)
    db = db_client()
    try:
        rows = db.table("reelspilot_analytics").select("*").eq(
            "user_id", user["id"]
        ).order("collected_at", desc=True).limit(100).execute().data or []
    except Exception:
        rows = []
    return {"analytics": rows}


@app.get("/api/content/{content_id}/preview")
def preview_content(content_id: str, request: Request):
    user = current_user(request)
    db = db_client()
    content = db.table("reelspilot_content").select(
        "video_path"
    ).eq("id", content_id).eq("user_id", user["id"]).maybe_single().execute().data
    if not content or not content.get("video_path"):
        raise HTTPException(404, "No rendered video is available for this content.")
    queue = db.table("reelspilot_queue").select(
        "deleted_from_storage,permalink,youtube_url"
    ).eq("content_id", content_id).eq("user_id", user["id"]).maybe_single().execute().data
    if queue and queue.get("deleted_from_storage"):
        raise HTTPException(410, "The private video file was cleaned up after confirmed publishing. Use the published platform links in your video library.")
    path = content["video_path"]
    if not path.startswith(user["id"] + "/") or ".." in path.split("/"):
        raise HTTPException(403, "Video path is outside this workspace.")
    signed = db.storage.from_("reels-queue").create_signed_url(path, 600)
    url = signed.get("signedURL") or signed.get("signedUrl")
    if not url:
        raise HTTPException(502, "Could not prepare a secure preview link.")
    if url.startswith("/"):
        url = SUPABASE_URL.rstrip("/") + url
    return {"url": url, "expires_in": 600}


@app.put("/api/content/{content_id}/schedule")
def schedule_content(content_id: str, payload: ScheduleRequest, request: Request):
    user = current_user(request)
    scheduled_at = payload.scheduled_at
    if scheduled_at.tzinfo is None:
        raise HTTPException(400, "Choose a date and time with a valid timezone.")
    scheduled_at = scheduled_at.astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    if scheduled_at <= now:
        raise HTTPException(400, "Choose a future publishing time.")
    if scheduled_at > now + timedelta(days=365):
        raise HTTPException(400, "Scheduling is limited to the next 12 months.")
    db = db_client()
    content = db.table("reelspilot_content").select("id,status").eq(
        "id", content_id
    ).eq("user_id", user["id"]).maybe_single().execute().data
    if not content:
        raise HTTPException(404, "This content item was not found in your workspace.")
    if content["status"] not in {"review", "scheduled", "approved"}:
        raise HTTPException(409, "Only a reviewed or scheduled video can be rescheduled.")
    queued = db.table("reelspilot_queue").select("id").eq(
        "content_id", content_id
    ).eq("user_id", user["id"]).maybe_single().execute().data
    if not queued:
        raise HTTPException(409, "The rendered video is not in the publishing queue yet.")
    profile = db.table("reelspilot_profiles").select("approval_required").eq("user_id", user["id"]).maybe_single().execute().data or {}
    approval_required = profile.get("approval_required", True)
    db.table("reelspilot_content").update({
        "scheduled_at": scheduled_at.isoformat(),
        "status": "review" if approval_required else "scheduled",
        "updated_at": now.isoformat()
    }).eq("id", content_id).eq("user_id", user["id"]).execute()
    if not approval_required:
        db.table("reelspilot_queue").update({"status": "pending", "youtube_status": "pending"}).eq("content_id", content_id).eq("user_id", user["id"]).execute()
    return {"status": "scheduled", "scheduled_at": scheduled_at.isoformat(),
            "approval_required": approval_required, "message": "Publishing time saved."}


@app.post("/api/content/{content_id}/approve")
def approve_content(content_id: str, request: Request):
    user = current_user(request)
    db = db_client()
    content = db.table("reelspilot_content").select("id,status,scheduled_at").eq("id", content_id).eq("user_id", user["id"]).maybe_single().execute().data
    if not content:
        raise HTTPException(404, "This content item was not found in your workspace.")
    if content["status"] != "review":
        raise HTTPException(409, "Only videos waiting for review can be approved.")
    queued = db.table("reelspilot_queue").select("id").eq("content_id", content_id).eq("user_id", user["id"]).maybe_single().execute().data
    if not queued:
        raise HTTPException(409, "The rendered video is not in the publishing queue yet.")
    db.table("reelspilot_queue").update({
        "status": "pending", "youtube_status": "pending"
    }).eq("content_id", content_id).eq("user_id", user["id"]).execute()
    db.table("reelspilot_content").update({
        "status": "scheduled" if content.get("scheduled_at") else "approved", "updated_at": datetime.now(timezone.utc).isoformat()
    }).eq("id", content_id).eq("user_id", user["id"]).execute()
    return {"status": "approved", "scheduled_at": content.get("scheduled_at"), "message": "Approved. The publishing worker will publish at the scheduled time."}


@app.post("/api/content/{content_id}/retry")
def retry_content(content_id: str, request: Request):
    user = current_user(request)
    db = db_client()
    content = db.table("reelspilot_content").select(
        "id,status,video_path"
    ).eq("id", content_id).eq("user_id", user["id"]).maybe_single().execute().data
    if not content:
        raise HTTPException(404, "This content item was not found in your workspace.")
    if content["status"] != "failed" or content.get("video_path"):
        raise HTTPException(409, "Only failed generations without a rendered video can be retried.")
    active_jobs = db.table("reelspilot_jobs").select("id").eq(
        "user_id", user["id"]
    ).eq("job_type", "generate").in_("status", ["queued", "running"]).limit(3).execute().data or []
    if len(active_jobs) >= 2:
        raise HTTPException(429, "You already have two videos in production.")
    job = db.table("reelspilot_jobs").select("id,attempts").eq(
        "content_id", content_id
    ).eq("user_id", user["id"]).eq("job_type", "generate").order(
        "created_at", desc=True
    ).limit(1).execute().data
    if not job:
        raise HTTPException(404, "The original generation job was not found.")
    if int(job[0].get("attempts") or 0) >= 3:
        raise HTTPException(429, "This video has reached its three generation attempts.")
    db.table("reelspilot_jobs").update({
        "status": "queued", "attempts": int(job[0].get("attempts") or 0), "error": None,
        "run_after": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }).eq("id", job[0]["id"]).eq("user_id", user["id"]).execute()
    db.table("reelspilot_content").update({
        "status": "queued", "updated_at": datetime.now(timezone.utc).isoformat()
    }).eq("id", content_id).eq("user_id", user["id"]).execute()
    return {"status": "queued", "message": "Generation has been queued again."}


@app.get("/api/connections")
def list_connections(request: Request):
    user = current_user(request)
    db = db_client()
    rows = db.table("reelspilot_connections").select(
        "provider,external_account_id,account_name,token_expires_at,scopes,connected_at,updated_at"
    ).eq("user_id", user["id"]).execute().data or []
    return {"connections": rows}


@app.post("/api/connections/{provider}/start")
def start_connection(provider: str, request: Request):
    user = current_user(request)
    if provider not in {"instagram", "youtube"}:
        raise HTTPException(404, "Unsupported social platform.")
    db = db_client()
    state = oauth_state(db, user["id"], provider)
    if provider == "instagram":
        client_id = os.getenv("INSTAGRAM_APP_ID", "").strip()
        if not client_id:
            raise HTTPException(503, "Meta OAuth app credentials are not configured.")
        redirect_uri = f"{API_PUBLIC_URL}/api/oauth/instagram/callback"
        params = {
            "client_id": client_id, "redirect_uri": redirect_uri, "state": state,
            "response_type": "code",
            "scope": "pages_show_list,pages_read_engagement,instagram_basic,instagram_content_publish",
        }
        url = "https://www.facebook.com/" + API_VERSION + "/dialog/oauth?" + urlencode(params)
    else:
        client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
        if not client_id:
            raise HTTPException(503, "Google OAuth client credentials are not configured.")
        redirect_uri = f"{API_PUBLIC_URL}/api/oauth/youtube/callback"
        params = {
            "client_id": client_id, "redirect_uri": redirect_uri, "state": state,
            "response_type": "code", "access_type": "offline", "prompt": "consent",
            "include_granted_scopes": "true",
            "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/yt-analytics.readonly",
        }
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
    return {"authorization_url": url}


@app.get("/api/oauth/instagram/callback")
def instagram_callback(code: str = "", state: str = "", error: str = ""):
    if error:
        return safe_redirect("connection_error", "Instagram authorisation was cancelled.")
    try:
        db = db_client()
        owner = consume_oauth_state(db, state, "instagram")
        app_id = os.getenv("INSTAGRAM_APP_ID", "").strip()
        app_secret = os.getenv("INSTAGRAM_APP_SECRET", "").strip()
        if not code or not app_id or not app_secret:
            raise RuntimeError("Meta OAuth configuration is incomplete.")
        redirect_uri = f"{API_PUBLIC_URL}/api/oauth/instagram/callback"
        token_response = requests.get(f"{META_GRAPH}/oauth/access_token", params={
            "client_id": app_id, "client_secret": app_secret, "redirect_uri": redirect_uri, "code": code,
        }, timeout=30)
        token_payload = check_meta_response(token_response, "authorization-code exchange")
        short_token = token_payload.get("access_token")
        if not short_token:
            raise RuntimeError("Meta authorization-code exchange returned no access token.")
        long_response = requests.get(f"{META_GRAPH}/oauth/access_token", params={
            "grant_type": "fb_exchange_token", "client_id": app_id, "client_secret": app_secret,
            "fb_exchange_token": short_token,
        }, timeout=30)
        token_data = check_meta_response(long_response, "long-lived token exchange")
        token = token_data.get("access_token")
        if not token:
            raise RuntimeError("Meta long-lived token exchange returned no access token.")
        # Verify the granted permissions and discover Pages. Business portfolio
        # assignments can be exposed through the assigned_pages edge rather than
        # the classic /me/accounts edge, so try both without requiring
        # business_management or exposing credentials in logs.
        permission_response = requests.get(f"{META_GRAPH}/me/permissions", params={
            "access_token": token,
        }, timeout=30)
        permission_payload = check_meta_response(permission_response, "Meta permission verification")
        granted = {
            item.get("permission") for item in permission_payload.get("data", [])
            if item.get("status") == "granted"
        }
        required = {"pages_show_list", "pages_read_engagement", "instagram_basic", "instagram_content_publish"}
        missing = sorted(required - granted)
        pages = []
        pages_response = requests.get(f"{META_GRAPH}/me/accounts", params={
            "fields": "id,name,access_token", "access_token": token,
        }, timeout=30)
        pages_payload = check_meta_response(pages_response, "Facebook Page lookup")
        pages = pages_payload.get("data", [])

        # Fallback for Pages assigned through a Meta Business portfolio.
        if not pages:
            me_response = requests.get(f"{META_GRAPH}/me", params={
                "fields": "id", "access_token": token,
            }, timeout=30)
            me_payload = check_meta_response(me_response, "Meta user lookup")
            user_id = me_payload.get("id")
            if user_id:
                assigned_response = requests.get(f"{META_GRAPH}/{user_id}/assigned_pages", params={
                    "access_token": token,
                }, timeout=30)
                if assigned_response.ok:
                    assigned_payload = assigned_response.json()
                    for assigned_page in assigned_payload.get("data", []):
                        page_id = assigned_page.get("id")
                        if not page_id:
                            continue
                        detail_response = requests.get(f"{META_GRAPH}/{page_id}", params={
                            "fields": "id,name,access_token", "access_token": token,
                        }, timeout=30)
                        if detail_response.ok:
                            page_detail = detail_response.json()
                            if page_detail.get("id"):
                                pages.append(page_detail)

        if not pages:
            if missing:
                raise RuntimeError(
                    "Meta did not grant these required permissions: " + ", ".join(missing)
                    + ". Re-authorise ReelsPilot and enable all requested Page and Instagram permissions."
                )
            raise RuntimeError(
                "Meta granted the requested permissions, but returned no Pages from /me/accounts "
                "or the business-assigned Pages lookup. The logged-in Facebook profile may not be "
                "exposed as a business-scoped user to this app. Check Meta app access and business assignment."
            )
        linked = None
        instagram = None
        for page in pages:
            page_token = page.get("access_token") or token
            instagram_response = requests.get(f"{META_GRAPH}/{page['id']}", params={
                "fields": "instagram_business_account{id,username}",
                "access_token": page_token,
            }, timeout=30)
            page_payload = check_meta_response(instagram_response, "Instagram account lookup for Page " + str(page.get("id", "unknown")))
            instagram = page_payload.get("instagram_business_account")
            if instagram and instagram.get("id"):
                linked = page
                break
        if not linked or not instagram:
            raise RuntimeError("Meta returned Facebook Pages, but none exposed a linked Instagram Professional account. Check the Page-to-Instagram connection and grant the app Instagram and Page permissions.")
        page_token = linked.get("access_token") or token
        save_connection(db, owner["user_id"], "instagram", str(instagram["id"]),
                        instagram.get("username") or linked.get("name") or "Instagram account",
                        page_token, None, token_data.get("expires_in"),
                        ["pages_show_list", "pages_read_engagement", "instagram_basic", "instagram_content_publish"],
                        {"page_id": linked.get("id"), "page_name": linked.get("name")})
        db.table("reelspilot_queue").update({"status": "pending"}).eq("user_id", owner["user_id"]).eq("status", "not_connected").execute()
        return safe_redirect("connected", "Instagram")
    except Exception as exc:
        # Surface only safe, actionable diagnostics. Never expose provider URLs,
        # access tokens, app secrets, authorization codes or OAuth state.
        if isinstance(exc, RuntimeError):
            diagnostic = str(exc)[:500]
        elif isinstance(exc, HTTPException):
            diagnostic = str(exc.detail)[:500]
        else:
            diagnostic = f"Server error ({type(exc).__name__}). Check the API deployment configuration."
        logger.error("Instagram OAuth callback failed; diagnostic=%s", diagnostic)
        return safe_redirect("connection_error", diagnostic)


@app.get("/api/oauth/youtube/callback")
def youtube_callback(code: str = "", state: str = "", error: str = ""):
    if error:
        return safe_redirect("connection_error", "YouTube authorisation was cancelled.")
    try:
        db = db_client()
        owner = consume_oauth_state(db, state, "youtube")
        client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
        client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
        if not code or not client_id or not client_secret:
            raise RuntimeError("Google OAuth configuration is incomplete.")
        redirect_uri = f"{API_PUBLIC_URL}/api/oauth/youtube/callback"
        token_response = requests.post("https://oauth2.googleapis.com/token", data={
            "code": code, "client_id": client_id, "client_secret": client_secret,
            "redirect_uri": redirect_uri, "grant_type": "authorization_code",
        }, timeout=30)
        token_response.raise_for_status()
        token_data = token_response.json()
        access_token = token_data["access_token"]
        channel_response = requests.get("https://www.googleapis.com/youtube/v3/channels", params={
            "part": "snippet", "mine": "true",
        }, headers={"Authorization": f"Bearer {access_token}"}, timeout=30)
        channel_response.raise_for_status()
        channels = channel_response.json().get("items", [])
        if not channels:
            raise RuntimeError("No YouTube channel was found for this Google account.")
        channel = channels[0]
        save_connection(db, owner["user_id"], "youtube", channel["id"],
                        channel.get("snippet", {}).get("title") or "YouTube channel",
                        access_token, token_data.get("refresh_token"), token_data.get("expires_in"),
                        ["youtube.upload", "youtube.readonly", "yt-analytics.readonly"],
                        {"channel_id": channel["id"]})
        db.table("reelspilot_queue").update({"youtube_status": "pending"}).eq("user_id", owner["user_id"]).eq("youtube_status", "not_connected").execute()
        return safe_redirect("connected", "YouTube")
    except Exception as exc:
        logger.error("YouTube OAuth callback failed; exception_type=%s", type(exc).__name__)
        return safe_redirect("connection_error", "YouTube connection failed on the server. Open Render Logs for the YouTube OAuth callback error.")


@app.delete("/api/connections/{provider}")
def disconnect(provider: str, request: Request):
    user = current_user(request)
    if provider not in {"instagram", "youtube"}:
        raise HTTPException(404, "Unsupported social platform.")
    db = db_client()
    rows = db.table("reelspilot_connections").select(
        "access_token_ciphertext,refresh_token_ciphertext"
    ).eq("user_id", user["id"]).eq("provider", provider).execute().data or []
    # Best-effort provider revocation. Removing the encrypted local credential
    # remains authoritative even if the provider revoke endpoint is unavailable.
    for row in rows:
        try:
            token = decrypt_token(row.get("refresh_token_ciphertext")) or decrypt_token(row.get("access_token_ciphertext"))
            if provider == "youtube" and token:
                requests.post("https://oauth2.googleapis.com/revoke", params={"token": token}, timeout=10)
            elif provider == "instagram" and token:
                requests.delete(f"{META_GRAPH}/me/permissions", params={"access_token": token}, timeout=10)
        except Exception:
            pass
    db.table("reelspilot_connections").delete().eq("user_id", user["id"]).eq("provider", provider).execute()
    return {"status": "disconnected", "provider": provider}
