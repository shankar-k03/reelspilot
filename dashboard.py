import os
import pandas as pd
import streamlit as st
from database import get_all_reels

st.set_page_config(page_title="ReelsPilot Analytics", page_icon="🎬", layout="wide")

st.title("🎬 ReelsPilot Analytics")
st.caption("Live, read-only view of your ReelsPilot Supabase publishing queue.")

@st.cache_data(ttl=60, show_spinner="Loading your publishing queue...")
def load_data():
    return get_all_reels()

try:
    records = load_data()
except Exception as exc:
    st.error("Could not connect to Supabase.")
    st.code(str(exc))
    st.info("Check that SUPABASE_URL and SUPABASE_SECRET_KEY are set in this terminal, then restart Streamlit.")
    st.stop()

if not records:
    st.info("Your Supabase queue is empty. New generated Reels will appear here.")
    if st.button("Refresh"):
        st.cache_data.clear()
        st.rerun()
    st.stop()

df = pd.DataFrame(records)
for column in ("id", "status", "youtube_status", "scheduled_date"):
    if column not in df.columns:
        df[column] = ""

def count_status(column, value):
    return int(df[column].fillna("").astype(str).str.lower().eq(value).sum())

# Summary metrics
a, b, c, d, e = st.columns(5)
a.metric("Total Reels", len(df))
b.metric("Instagram published", count_status("status", "published"))
c.metric("YouTube published", count_status("youtube_status", "published"))
d.metric("Pending", count_status("status", "pending") + count_status("youtube_status", "pending"))
e.metric("Failed", count_status("status", "failed") + count_status("youtube_status", "failed"))

st.divider()
left, right = st.columns([1, 1])
with left:
    st.subheader("Instagram status")
    st.bar_chart(df["status"].fillna("unknown").astype(str).value_counts())
with right:
    st.subheader("YouTube status")
    st.bar_chart(df["youtube_status"].fillna("unknown").astype(str).value_counts())

st.subheader("Publishing queue")
status_options = sorted(set(
    df["status"].fillna("unknown").astype(str).tolist()
    + df["youtube_status"].fillna("unknown").astype(str).tolist()
))
selected_status = st.multiselect("Filter by status", status_options, default=status_options)
mask = (
    df["status"].fillna("unknown").astype(str).isin(selected_status)
    | df["youtube_status"].fillna("unknown").astype(str).isin(selected_status)
)
filtered = df.loc[mask].copy()
if "scheduled_date" in filtered.columns:
    filtered["_sort_date"] = pd.to_datetime(filtered["scheduled_date"], errors="coerce")
    filtered = filtered.sort_values("_sort_date", ascending=False, na_position="last").drop(columns="_sort_date")

queue_columns = [
    "id", "scheduled_date", "status", "youtube_status", "attempts",
    "youtube_attempts", "error", "youtube_error"
]
visible = [column for column in queue_columns if column in filtered.columns]
st.dataframe(filtered[visible], width="stretch", hide_index=True)

st.subheader("Published links")
links = []
for item in records:
    youtube_url = item.get("youtube_url") or (
        "https://www.youtube.com/shorts/" + item["youtube_video_id"]
        if item.get("youtube_video_id") else ""
    )
    links.append({
        "Reel ID": item.get("id", ""),
        "Instagram": item.get("permalink") or "",
        "YouTube": youtube_url,
        "Instagram status": item.get("status", ""),
        "YouTube status": item.get("youtube_status", ""),
    })
st.dataframe(
    pd.DataFrame(links),
    width="stretch",
    hide_index=True,
    column_config={
        "Instagram": st.column_config.LinkColumn("Instagram"),
        "YouTube": st.column_config.LinkColumn("YouTube"),
    },
)

st.subheader("Platform performance")
metric_fields = [
    "instagram_views", "instagram_reach", "instagram_likes",
    "instagram_comments", "instagram_shares", "youtube_views",
    "youtube_likes", "youtube_comments",
]
available = [field for field in metric_fields if field in df.columns]
if available:
    metric_frame = df[["id"] + available].copy() if "id" in df.columns else df[available].copy()
    for field in available:
        metric_frame[field] = pd.to_numeric(metric_frame[field], errors="coerce")
    st.dataframe(metric_frame, width="stretch", hide_index=True)
    numeric_metrics = [field for field in available if metric_frame[field].notna().any()]
    if numeric_metrics:
        st.bar_chart(metric_frame.set_index("id")[numeric_metrics] if "id" in metric_frame.columns else metric_frame[numeric_metrics])
else:
    st.info(
        "Real views, reach, watch time and engagement are not stored in the current queue. "
        "This dashboard will not invent performance numbers. To add them, ReelsPilot needs "
        "Instagram Insights and YouTube Analytics API permissions plus a metrics collection job."
    )

st.subheader("Recent content")
if "caption" in df.columns:
    recent = df[[column for column in ("id", "caption", "scheduled_date") if column in df.columns]].copy()
    recent["caption"] = recent["caption"].fillna("").astype(str).str.split("\\n").str[0]
    st.dataframe(recent.head(20), width="stretch", hide_index=True)
else:
    st.caption("No caption field is available in the current queue records.")

if st.button("Refresh dashboard"):
    st.cache_data.clear()
    st.rerun()

st.caption("Read-only dashboard • Refreshes cached queue data every 60 seconds • Does not publish, edit, or delete videos.")
