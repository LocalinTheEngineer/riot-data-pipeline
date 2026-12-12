"""Streamlit dashboard: streamlit run dashboard/app.py"""
import sys
from pathlib import Path

import pandas as pd
import psycopg
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))
from src.config import DATABASE_URL  # noqa: E402

st.set_page_config(page_title="Apex Meta Tracker", layout="wide")
st.title("Apex Meta Tracker (TR)")
st.caption("Ranked solo queue, Challenger / Grandmaster / Master")


@st.cache_data(ttl=300)
def query(sql: str) -> pd.DataFrame:
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute(sql)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


totals = query(
    """
    SELECT (SELECT count(*) FROM raw.matches)              AS matches,
           (SELECT count(*) FROM raw.players)              AS players,
           (SELECT max(finished_at) AT TIME ZONE 'Europe/Istanbul'
              FROM pipeline_runs
             WHERE status = 'success')                     AS last_run
    """
).iloc[0]

c1, c2, c3 = st.columns(3)
c1.metric("Matches", int(totals["matches"]))
c2.metric("Players tracked", int(totals["players"]))
c3.metric("Last successful run", str(totals["last_run"])[:16] if totals["last_run"] else "never")

min_games = st.slider("Minimum games per champion", 1, 50, 5)

champs = query(
    """
    SELECT champion_name,
           count(*)                                  AS games,
           round(avg(win::int) * 100, 1)::float      AS win_rate,
           round(avg((kills + assists)::numeric / greatest(deaths, 1)), 2)::float AS kda
    FROM analytics.participants
    GROUP BY champion_name
    """
)
if champs.empty:
    st.info("No match data yet. Run the pipeline first: python -m src.pipeline")
else:
    champs = champs.astype({"games": int, "win_rate": float, "kda": float})
    champs = champs[champs["games"] >= min_games]

    left, right = st.columns(2)
    left.subheader("Most picked")
    left.bar_chart(champs.nlargest(15, "games").set_index("champion_name")["games"])
    right.subheader("Highest win rate")
    right.bar_chart(champs.nlargest(15, "win_rate").set_index("champion_name")["win_rate"])

    st.subheader("All champions")
    st.dataframe(champs.sort_values("games", ascending=False), use_container_width=True)

st.subheader("Pipeline runs")
st.dataframe(query("SELECT * FROM pipeline_runs ORDER BY id DESC LIMIT 20"), use_container_width=True)
