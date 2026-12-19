import streamlit as st
import pandas as pd
import plotly.express as px
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

st.set_page_config(page_title="Earthquake Monitoring", page_icon="🌍", layout="wide")
st.title("🌍 Global Earthquake Monitoring Dashboard")
st.caption("Pipeline: USGS API → PySpark (Google Colab) → Supabase PostgreSQL → Streamlit Cloud")

MAG_ORDER = ["Minor", "Light", "Moderate", "Strong"]
DEPTH_ORDER = ["Shallow", "Intermediate", "Deep", "Unknown"]

def magnitude_category(m):
    if m < 3.0:
        return "Minor"
    elif m < 4.0:
        return "Light"
    elif m < 5.0:
        return "Moderate"
    return "Strong"

def depth_category(d):
    if pd.isna(d):
        return "Unknown"
    if d < 70:
        return "Shallow"
    elif d <= 300:
        return "Intermediate"
    return "Deep"

@st.cache_resource
def get_engine():
    cfg = st.secrets["database"]
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=cfg["user"],
        password=cfg["password"],
        host=cfg["host"],
        port=int(cfg["port"]),
        database=cfg["dbname"],
        query={"sslmode": "require"},
    )
    return create_engine(url, pool_pre_ping=True)

@st.cache_data(ttl=60)
def load_data():
    engine = get_engine()
    with engine.connect() as conn:
        df_clean = pd.read_sql(
            text("SELECT * FROM public.earthquakes_clean ORDER BY event_time DESC"),
            conn,
        )
        df_summary = pd.read_sql(
            text("SELECT * FROM public.earthquakes_summary ORDER BY total_events DESC"),
            conn,
        )
    return df_clean, df_summary

if st.button("🔄 Refresh Data from Supabase"):
    st.cache_data.clear()

df_clean, df_summary = load_data()
df_clean["magnitude_category"] = df_clean["magnitude"].apply(magnitude_category)
df_clean["depth_category"] = df_clean["depth_km"].apply(depth_category)

# Sidebar filters
st.sidebar.header("Filter Data")
min_mag = st.sidebar.slider("Minimum Magnitude", 0.0, 8.0, 2.0, 0.5)
selected_cats = st.sidebar.multiselect(
    "Magnitude Category", MAG_ORDER, default=MAG_ORDER
)
search_place = st.sidebar.text_input("Search Location (e.g., Alaska, Japan)")

filtered = df_clean[df_clean["magnitude"] >= min_mag].copy()
filtered = filtered[filtered["magnitude_category"].isin(selected_cats)]
if search_place:
    filtered = filtered[filtered["place"].str.contains(search_place, case=False, na=False)]

# KPI Metrics
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Events", len(filtered))
c2.metric("Average Magnitude", f"{filtered['magnitude'].mean():.2f}" if len(filtered) else "0.00")
c3.metric("Max Magnitude", f"{filtered['magnitude'].max():.2f}" if len(filtered) else "0.00")
c4.metric("Tsunami Alerts", int(filtered["tsunami"].fillna(0).sum()) if len(filtered) else 0)

# Charts & Map
col_left, col_right = st.columns([1, 1.3])
with col_left:
    st.subheader("Events by Magnitude Category")
    fig_bar = px.bar(
        df_summary,
        x="magnitude_category",
        y="total_events",
        color="magnitude_category",
        text="total_events",
    )
    st.plotly_chart(fig_bar, use_container_width=True)

    st.subheader("Depth Distribution")
    if len(filtered) > 0:
        depth_counts = (
            filtered["depth_category"]
            .value_counts()
            .reindex(DEPTH_ORDER, fill_value=0)
            .rename_axis("depth_category")
            .reset_index(name="total_events")
        )
        fig_depth = px.bar(
            depth_counts,
            x="depth_category",
            y="total_events",
            color="depth_category",
            text="total_events",
        )
        st.plotly_chart(fig_depth, use_container_width=True)

        fig_hist = px.histogram(
            filtered, x="depth_km", nbins=30, title="Depth (km) Histogram"
        )
        st.plotly_chart(fig_hist, use_container_width=True)
    else:
        st.info("No data for the selected filters.")

with col_right:
    st.subheader("Earthquake Epicenter Map")
    if len(filtered) > 0:
        st.map(filtered.rename(columns={"latitude": "lat", "longitude": "lon"}))

st.subheader("Cleaned Earthquake Records")
st.dataframe(filtered, use_container_width=True)
