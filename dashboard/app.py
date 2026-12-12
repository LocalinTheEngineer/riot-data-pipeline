"""Streamlit dashboard: streamlit run dashboard/app.py"""
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import psycopg
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))
from src.config import DATABASE_URL  # noqa: E402

st.set_page_config(page_title="Apex Meta Tracker", page_icon=":material/monitoring:", layout="wide")

# Dark-mode palette (see .streamlit/config.toml)
ACCENT = "#338ced"


@st.cache_data(ttl=300)
def query(sql: str, params: tuple | None = None) -> pd.DataFrame:
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def hbar(df: pd.DataFrame, field: str, title: str, fmt: str) -> alt.Chart:
    """Horizontal bar chart, sorted, one series (no legend)."""
    return (
        alt.Chart(df)
        .mark_bar(color=ACCENT, cornerRadiusEnd=4, height=14)
        .encode(
            y=alt.Y("champion_name:N", sort="-x", title=None),
            x=alt.X(f"{field}:Q", title=title),
            tooltip=[
                alt.Tooltip("champion_name:N", title="Champion"),
                alt.Tooltip(f"{field}:Q", title=title, format=fmt),
                alt.Tooltip("games:Q", title="Games"),
            ],
        )
        .properties(height=alt.Step(22))
    )


# ------------------------------------------------------------------ header
st.title("Apex Meta Tracker")
st.caption("TR ranked solo queue · Challenger / Grandmaster / Master")

totals = query(
    """
    SELECT (SELECT count(*) FROM raw.matches)                              AS matches,
           (SELECT count(*) FROM raw.players)                              AS players,
           (SELECT count(DISTINCT champion_name) FROM analytics.participants) AS champions,
           (SELECT max(finished_at) AT TIME ZONE 'Europe/Istanbul'
              FROM pipeline_runs WHERE status = 'success')                 AS last_run
    """
).iloc[0]

k1, k2, k3, k4 = st.columns(4)
k1.metric("Matches", f"{int(totals['matches']):,}", border=True)
k2.metric("Players tracked", f"{int(totals['players']):,}", border=True)
k3.metric("Champions seen", int(totals["champions"]), border=True)
k4.metric(
    "Last successful run",
    totals["last_run"].strftime("%d %b %H:%M") if pd.notna(totals["last_run"]) else "never",
    border=True,
)

champs = query(
    """
    SELECT champion_name,
           count(*)                                                        AS games,
           round(avg(win::int) * 100, 1)::float                            AS win_rate,
           round(avg((kills + assists)::numeric / greatest(deaths, 1)), 2)::float AS kda
    FROM analytics.participants
    GROUP BY champion_name
    """
)

tab_overview, tab_champs, tab_pipeline = st.tabs(["Overview", "Champions", "Pipeline"])

# ---------------------------------------------------------------- overview
with tab_overview:
    if champs.empty:
        st.info("No match data yet. Run the pipeline first: python -m src.pipeline")
    else:
        champs = champs.astype({"games": int, "win_rate": float, "kda": float})
        min_games = st.slider("Minimum games per champion", 1, 100, 20)
        shown = champs[champs["games"] >= min_games]

        left, right = st.columns(2)
        with left:
            st.subheader("Most picked")
            st.altair_chart(hbar(shown.nlargest(15, "games"), "games", "Games", ",d"), width="stretch")
        with right:
            st.subheader("Highest win rate")
            st.altair_chart(hbar(shown.nlargest(15, "win_rate"), "win_rate", "Win rate %", ".1f"), width="stretch")

# --------------------------------------------------------------- champions
with tab_champs:
    if champs.empty:
        st.info("No match data yet.")
    else:
        st.dataframe(
            champs.sort_values("games", ascending=False),
            hide_index=True,
            width="stretch",
            column_config={
                "champion_name": "Champion",
                "games": st.column_config.NumberColumn("Games", format="%d"),
                "win_rate": st.column_config.NumberColumn("Win rate", format="%.1f%%"),
                "kda": st.column_config.NumberColumn("KDA", format="%.2f"),
            },
        )

# ---------------------------------------------------------------- pipeline
with tab_pipeline:
    st.dataframe(
        query("SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 20"),
        hide_index=True,
        width="stretch",
    )
