import os
from supabase import create_client

def get_database():
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_SECRET_KEY")

    if not url or not key:
        raise RuntimeError("Supabase credentials missing.")

    return create_client(url, key)

def _tenant_query(query):
    """Never let the legacy single-account workflow see SaaS tenant rows."""
    user_id = os.getenv("REELSPILOT_USER_ID", "").strip()
    if user_id:
        return query.eq("user_id", user_id)
    return query.is_("user_id", "null")


def get_all_reels():
    db = get_database()
    response = _tenant_query(db.table("reelspilot_queue").select("*")).execute()
    return response.data


def save_reel(reel):
    db = get_database()
    db.table("reelspilot_queue").upsert(reel).execute()


def update_reel(reel_id, updates):
    db = get_database()
    query = db.table("reelspilot_queue").update(updates).eq("id", reel_id)
    _tenant_query(query).execute()


def delete_reel(reel_id):
    db = get_database()
    query = db.table("reelspilot_queue").delete().eq("id", reel_id)
    _tenant_query(query).execute()
