import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

st.set_page_config(
    page_title="Earthquake Monitoring",
    page_icon="🌍",
    layout="wide",
)

st.title("🌍 Global Earthquake Monitoring Dashboard")
st.caption("Pipeline: USGS API → PySpark (Google Colab) → Supabase PostgreSQL → Streamlit Cloud")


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


@st.cache_data(ttl=60, show_spinner="Memuat data gempa dari Supabase...")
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

    # Normalisasi tipe data penting agar aman saat difilter & divisualisasikan
    if not df_clean.empty:
        df_clean["magnitude"] = pd.to_numeric(df_clean["magnitude"], errors="coerce")
        df_clean["latitude"] = pd.to_numeric(df_clean["latitude"], errors="coerce")
        df_clean["longitude"] = pd.to_numeric(df_clean["longitude"], errors="coerce")
        if "tsunami" in df_clean.columns:
            df_clean["tsunami"] = pd.to_numeric(df_clean["tsunami"], errors="coerce").fillna(0)

    return df_clean, df_summary


# Tombol refresh
if st.button("🔄 Refresh Data from Supabase"):
    st.cache_data.clear()
    st.rerun()

try:
    df_clean, df_summary = load_data()
except Exception as e:
    st.error(f"Gagal memuat data dari Supabase: {e}")
    st.stop()

# Sidebar filters
st.sidebar.header("Filter Data")
min_mag = st.sidebar.slider("Minimum Magnitude", 0.0, 8.0, 2.0, 0.5)
search_place = st.sidebar.text_input("Search Location (e.g., Alaska, Japan)")

filtered = df_clean.dropna(subset=["magnitude"]).copy()
filtered = filtered[filtered["magnitude"] >= min_mag]

if search_place.strip():
    filtered = filtered[
        filtered["place"].astype(str).str.contains(search_place.strip(), case=False, na=False, regex=False)
    ]

# KPI Metrics
total_events = len(filtered)
avg_mag = f"{filtered['magnitude'].mean():.2f}" if total_events > 0 else "0.00"
max_mag = f"{filtered['magnitude'].max():.2f}" if total_events > 0 else "0.00"
tsunami_alerts = int(filtered["tsunami"].sum()) if (total_events > 0 and "tsunami" in filtered.columns) else 0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Events", total_events)
c2.metric("Average Magnitude", avg_mag)
c3.metric("Max Magnitude", max_mag)
c4.metric("Tsunami Alerts", tsunami_alerts)

# Charts & Map
col_left, col_right = st.columns([1, 1.3])

with col_left:
    st.subheader("Events by Magnitude Category")
    if not df_summary.empty:
        fig_bar = px.bar(
            df_summary,
            x="magnitude_category",
            y="total_events",
            color="magnitude_category",
            text="total_events",
        )
        fig_bar.update_layout(showlegend=False)
        st.plotly_chart(fig_bar, width="stretch")
    else:
        st.info("Data ringkasan kategori magnitudo belum tersedia.")

with col_right:
    st.subheader("Earthquake Epicenter Map")
    map_df = (
        filtered[["latitude", "longitude"]]
        .dropna()
        .rename(columns={"latitude": "lat", "longitude": "lon"})
    )
    if not map_df.empty:
        st.map(map_df)
    else:
        st.info("Tidak ada koordinat valid untuk ditampilkan pada peta.")

st.subheader("Cleaned Earthquake Records")
st.dataframe(filtered, width="stretch")
