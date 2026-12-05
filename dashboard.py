import pandas as pd
import streamlit as st
from database import get_all_reels

st.set_page_config(page_title="ReelsPilot Analytics", page_icon="🎬", layout="wide")
st.title("🎬 ReelsPilot Analytics")
st.caption("Read-only dashboard connected to your existing Supabase queue.")

@st.cache_data(ttl=60)
def load_data():
    return get_all_reels()

try:
    records = load_data()
except Exception as exc:
    st.error("Supabase connection failed. Check SUPABASE_URL and SUPABASE_SECRET_KEY.")
    st.code(str(exc))
    st.stop()

if not records:
    st.info("No Reels in the queue yet.")
    st.stop()

df = pd.DataFrame(records)
for column in ("status", "youtube_status", "scheduled_date", "id"):
    if column not in df:
        df[column] = ""

def number(column, value):
    return int(df[column].fillna("").astype(str).eq(value).sum())

one, two, three, four, five = st.columns(5)
one.metric("Total queued", len(df))
two.metric("Instagram published", number("status", "published"))
three.metric("YouTube published", number("youtube_status", "published"))
four.metric("Pending Instagram", number("status", "pending"))
five.metric("Failed Instagram", number("status", "failed"))

st.subheader("Publishing queue")
visible = [c for c in ("id", "scheduled_date", "status", "youtube_status",
                       "attempts", "youtube_attempts", "error", "youtube_error")
           if c in df.columns]
st.dataframe(df[visible].sort_values("scheduled_date", ascending=False),
             use_container_width=True, hide_index=True)

st.subheader("Published links")
links = []
for item in records:
    links.append({
        "Reel": item.get("id", ""),
        "Instagram": item.get("permalink") or "",
        "YouTube": item.get("youtube_url") or (
            "https://www.youtube.com/shorts/" + item["youtube_video_id"]
            if item.get("youtube_video_id") else ""
        ),
        "Instagram status": item.get("status", ""),
        "YouTube status": item.get("youtube_status", ""),
    })
st.dataframe(pd.DataFrame(links), use_container_width=True, hide_index=True,
             column_config={
                 "Instagram": st.column_config.LinkColumn("Instagram"),
                 "YouTube": st.column_config.LinkColumn("YouTube"),
             })

st.subheader("Performance analytics")
metric_fields = ["instagram_views", "instagram_reach", "instagram_likes",
                 "instagram_comments", "instagram_shares", "youtube_views",
                 "youtube_likes", "youtube_comments"]
available = [field for field in metric_fields if field in df.columns]
if available:
    st.dataframe(df[[field for field in ["id"] + available if field in df.columns]],
                 use_container_width=True, hide_index=True)
else:
    st.info(
        "The current Supabase queue does not store platform insight metrics yet. "
        "Views, reach and retention are not guessed. Connecting real Instagram Insights "
        "and YouTube Analytics requires additional API permissions and a metrics table."
    )

st.subheader("Recent topics")
if "caption" in df.columns:
    recent = df[["id", "caption"]].copy()
    recent["caption"] = recent["caption"].fillna("").astype(str).str.split("\n").str[0]
    st.dataframe(recent, use_container_width=True, hide_index=True)

if st.button("Refresh dashboard"):
    st.cache_data.clear()
    st.rerun()

st.caption("Read-only. Refreshes cached data every 60 seconds. It cannot publish or delete videos.")
