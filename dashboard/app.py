"""Streamlit dashboard: streamlit run dashboard/app.py"""
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import psycopg
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))
from dashboard.ddragon import fetch_champion_index, lookup  # noqa: E402
from dashboard.health import STATUS_LABELS, duration_minutes, run_state  # noqa: E402
from dashboard.filters import PATCH_SQL, ROLE_LABELS, TIERS, build_where, patch_sort_key  # noqa: E402
from src.config import DATABASE_URL  # noqa: E402

st.set_page_config(page_title="Apex Meta Tracker", page_icon=":material/monitoring:", layout="wide")

# Dark-mode palette (see .streamlit/config.toml)
ACCENT = "#338ced"


@st.cache_data(ttl=300)
def query(sql: str, params: list | None = None) -> pd.DataFrame:
    with psycopg.connect(DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def champion_index() -> dict:
    return fetch_champion_index()


def add_champion_info(df: pd.DataFrame) -> pd.DataFrame:
    """Add display name ('Wukong') and icon url columns next to the raw id."""
    if df.empty:
        return df.assign(champion="", icon=None)
    index = champion_index()
    info = df["champion_name"].map(lambda c: lookup(index, c))
    return df.assign(champion=info.str[0], icon=info.str[1])


def meta_scatter(df: pd.DataFrame) -> alt.Chart:
    """Pick rate vs win rate, one icon per champion, with 50% and average-pick guides."""
    base = alt.Chart(df).encode(
        x=alt.X("pick_rate:Q", title="Pick rate % (share of matches)", scale=alt.Scale(zero=True)),
        y=alt.Y("win_rate:Q", title="Win rate %", scale=alt.Scale(zero=False)),
        tooltip=[
            alt.Tooltip("champion:N", title="Champion"),
            alt.Tooltip("pick_rate:Q", title="Pick rate %", format=".1f"),
            alt.Tooltip("win_rate:Q", title="Win rate %", format=".1f"),
            alt.Tooltip("games:Q", title="Games", format=",d"),
            alt.Tooltip("kda:Q", title="KDA", format=".2f"),
        ],
    )
    if df["icon"].notna().all():
        points = base.mark_image(width=28, height=28).encode(url="icon:N")
    else:  # Data Dragon offline: plain dots
        points = base.mark_circle(size=90, color=ACCENT, opacity=0.9, stroke="#191919", strokeWidth=2)

    guide = {"color": "#9c9c9c", "strokeDash": [4, 4], "strokeWidth": 1}
    even = alt.Chart(pd.DataFrame({"y": [50]})).mark_rule(**guide).encode(y="y:Q")
    avg_pick = (
        alt.Chart(pd.DataFrame({"x": [df["pick_rate"].mean()]}))
        .mark_rule(**guide)
        .encode(x="x:Q")
    )
    return (even + avg_pick + points).properties(height=460).interactive()


def share_bars(df: pd.DataFrame, cat: str, field: str, title: str, guide: float | None = None) -> alt.Chart:
    """Vertical bars in a fixed category order, optional dashed reference line."""
    bars = (
        alt.Chart(df)
        .mark_bar(color=ACCENT, cornerRadiusEnd=4, width=alt.RelativeBandSize(0.6))
        .encode(
            x=alt.X(f"{cat}:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y(f"{field}:Q", title=title),
            tooltip=[
                alt.Tooltip(f"{cat}:N", title=" "),
                alt.Tooltip(f"{field}:Q", title=title, format=".1f"),
                alt.Tooltip("games:Q", title="Games", format=",d"),
            ],
        )
    )
    if guide is not None:
        rule = alt.Chart(pd.DataFrame({"y": [guide]})).mark_rule(
            color="#9c9c9c", strokeDash=[4, 4], strokeWidth=1
        ).encode(y="y:Q")
        bars = rule + bars
    return bars.properties(height=260)


def hbar(df: pd.DataFrame, field: str, title: str, fmt: str) -> alt.Chart:
    """Horizontal bar chart, sorted, one series (no legend)."""
    return (
        alt.Chart(df)
        .mark_bar(color=ACCENT, cornerRadiusEnd=4, height=14)
        .encode(
            y=alt.Y("champion:N", sort="-x", title=None),
            x=alt.X(f"{field}:Q", title=title),
            tooltip=[
                alt.Tooltip("champion:N", title="Champion"),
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

# ----------------------------------------------------------------- filters
patch_df = query(
    f"SELECT DISTINCT {PATCH_SQL} AS patch FROM analytics.participants p WHERE p.game_version IS NOT NULL"
)
patch_options = sorted(patch_df["patch"].tolist(), key=patch_sort_key, reverse=True)

f1, f2, f3 = st.columns([2, 3, 3])
sel_patches = f1.multiselect("Patch", patch_options, placeholder="All patches")
sel_roles = f2.pills(
    "Role", list(ROLE_LABELS), selection_mode="multi", format_func=ROLE_LABELS.get
)
pool = f3.segmented_control(
    "Players",
    ["All", *TIERS],
    default="All",
    help="Tier filters keep only the tracked apex players' own games, not their teammates'.",
)
where, params = build_where(sel_patches, sel_roles, None if pool in (None, "All") else pool)

champs = query(
    f"""
    SELECT p.champion_name,
           count(*)                                                        AS games,
           round(avg(p.win::int) * 100, 1)::float                          AS win_rate,
           round(avg((p.kills + p.assists)::numeric / greatest(p.deaths, 1)), 2)::float AS kda
    FROM analytics.participants p
    LEFT JOIN raw.players pl ON pl.puuid = p.puuid
    WHERE {where}
    GROUP BY p.champion_name
    """,
    params,
)
total_matches = int(
    query(
        f"""
        SELECT count(DISTINCT p.match_id) AS n
        FROM analytics.participants p
        LEFT JOIN raw.players pl ON pl.puuid = p.puuid
        WHERE {where}
        """,
        params,
    )["n"].iloc[0]
)
if not champs.empty:
    champs["pick_rate"] = (champs["games"].astype(float) * 100 / max(total_matches, 1)).round(1)
champs = add_champion_info(champs)
st.caption(f"{int(champs['games'].sum()) if not champs.empty else 0:,} champion picks match these filters")

tab_overview, tab_champs, tab_detail, tab_pipeline = st.tabs(
    ["Overview", "Champions", "Champion", "Pipeline"]
)

# ---------------------------------------------------------------- overview
with tab_overview:
    if champs.empty:
        st.info("No games match these filters yet. Widen the filters or run the pipeline: python -m src.pipeline")
    else:
        champs = champs.astype({"games": int, "win_rate": float, "kda": float, "pick_rate": float})
        min_games = st.slider("Minimum games per champion", 1, 100, 10)
        shown = champs[champs["games"] >= min_games]

        st.subheader("Meta map")
        st.caption(
            "Top right = picked often and winning. Dashed lines: 50% win rate and average pick rate. "
            "Scroll to zoom, drag to pan, hover for details."
        )
        if shown.empty:
            st.info("No champion has that many games with these filters. Lower the minimum.")
        else:
            st.altair_chart(meta_scatter(shown), width="stretch")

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
        st.info("No games match these filters.")
    else:
        champs = champs.astype({"games": int, "win_rate": float, "kda": float})
        st.dataframe(
            champs.sort_values("games", ascending=False),
            hide_index=True,
            width="stretch",
            row_height=40,
            column_order=["icon", "champion", "games", "pick_rate", "win_rate", "kda"],
            column_config={
                "icon": st.column_config.ImageColumn("", width="small"),
                "champion": "Champion",
                "games": st.column_config.NumberColumn("Games", format="%d"),
                "pick_rate": st.column_config.NumberColumn("Pick rate", format="%.1f%%"),
                "win_rate": st.column_config.NumberColumn("Win rate", format="%.1f%%"),
                "kda": st.column_config.NumberColumn("KDA", format="%.2f"),
            },
        )

# ------------------------------------------------------------ champion card
with tab_detail:
    if champs.empty:
        st.info("No games match these filters.")
    else:
        ordered = champs.sort_values("games", ascending=False)
        names = dict(zip(ordered["champion_name"], ordered["champion"]))
        pick = st.selectbox(
            "Champion", list(names), format_func=names.get, help="Sorted by games played"
        )
        row = ordered.set_index("champion_name").loc[pick]

        stats = query(
            f"""
            SELECT avg(p.kills)::float AS kills, avg(p.deaths)::float AS deaths,
                   avg(p.assists)::float AS assists,
                   avg(p.cs * 60.0 / nullif(p.game_duration_s, 0))::float AS cs_min,
                   avg(p.damage_to_champions)::float AS damage,
                   avg(p.gold_earned)::float AS gold,
                   avg(p.vision_score)::float AS vision
            FROM analytics.participants p
            LEFT JOIN raw.players pl ON pl.puuid = p.puuid
            WHERE {where} AND p.champion_name = %s
            """,
            [*params, pick],
        ).iloc[0]

        head_icon, head_text = st.columns([1, 11], vertical_alignment="center")
        if row["icon"]:
            head_icon.image(row["icon"], width=64)
        head_text.subheader(row["champion"])
        head_text.caption(f"{int(row['games']):,} games with the current filters")

        m = st.columns(4)
        m[0].metric(
            "Win rate", f"{row['win_rate']:.1f}%",
            delta=f"{row['win_rate'] - 50:+.1f} vs 50%", border=True,
        )
        m[1].metric("Pick rate", f"{row['pick_rate']:.1f}%", border=True)
        m[2].metric(
            "KDA", f"{row['kda']:.2f}",
            help=f"{stats['kills']:.1f} / {stats['deaths']:.1f} / {stats['assists']:.1f} average",
            border=True,
        )
        m[3].metric("CS / min", f"{stats['cs_min']:.1f}" if pd.notna(stats["cs_min"]) else "n/a", border=True)
        m = st.columns(4)
        m[0].metric("K / D / A", f"{stats['kills']:.1f} / {stats['deaths']:.1f} / {stats['assists']:.1f}", border=True)
        m[1].metric("Damage to champions", f"{stats['damage']:,.0f}", border=True)
        m[2].metric("Gold", f"{stats['gold']:,.0f}", border=True)
        m[3].metric("Vision score", f"{stats['vision']:.1f}", border=True)

        roles = query(
            f"""
            SELECT coalesce(p.team_position, '') AS role, count(*) AS games
            FROM analytics.participants p
            LEFT JOIN raw.players pl ON pl.puuid = p.puuid
            WHERE {where} AND p.champion_name = %s
            GROUP BY 1
            """,
            [*params, pick],
        )
        roles["role"] = roles["role"].map(lambda r: ROLE_LABELS.get(r, "Other"))
        roles = roles.groupby("role", as_index=False)["games"].sum()
        roles["share"] = roles["games"] * 100 / roles["games"].sum()
        role_order = [*ROLE_LABELS.values(), "Other"]
        roles = roles.set_index("role").reindex([r for r in role_order if r in set(roles["role"])]).reset_index()

        by_length = query(
            f"""
            SELECT CASE
                     WHEN p.game_duration_s < 1500 THEN '< 25 min'
                     WHEN p.game_duration_s < 1800 THEN '25-30 min'
                     WHEN p.game_duration_s < 2100 THEN '30-35 min'
                     ELSE '35+ min'
                   END AS length,
                   count(*) AS games,
                   (avg(p.win::int) * 100)::float AS win_rate
            FROM analytics.participants p
            LEFT JOIN raw.players pl ON pl.puuid = p.puuid
            WHERE {where} AND p.champion_name = %s
            GROUP BY 1
            """,
            [*params, pick],
        )
        length_order = ["< 25 min", "25-30 min", "30-35 min", "35+ min"]
        by_length = by_length.set_index("length").reindex(
            [x for x in length_order if x in set(by_length["length"])]
        ).reset_index()

        left, right = st.columns(2)
        with left:
            st.markdown("**Played in role**")
            st.altair_chart(share_bars(roles, "role", "share", "Share of games %"), width="stretch")
        with right:
            st.markdown("**Win rate by game length**")
            st.altair_chart(
                share_bars(by_length, "length", "win_rate", "Win rate %", guide=50), width="stretch"
            )
            st.caption("Rising to the right = scales into late game. Small bars may be noise.")

# ---------------------------------------------------------------- pipeline
with tab_pipeline:
    runs = query(
        """
        SELECT id, started_at, finished_at, status, matches_fetched, error
        FROM pipeline_runs ORDER BY id DESC LIMIT 50
        """
    )
    if runs.empty:
        st.info("The pipeline has not run yet.")
    else:
        now = pd.Timestamp.now(tz="UTC")
        runs["state"] = [
            run_state(r.status, r.started_at, None if pd.isna(r.finished_at) else r.finished_at, now)
            for r in runs.itertuples()
        ]
        runs["minutes"] = [
            duration_minutes(r.started_at, None if pd.isna(r.finished_at) else r.finished_at)
            for r in runs.itertuples()
        ]
        recent = runs.head(30)
        ok = recent[recent["state"] == "success"]

        week = query(
            """
            SELECT count(*) AS n FROM raw.matches
            WHERE ingested_at > now() - interval '7 days'
            """
        )["n"].iloc[0]

        h = st.columns(4)
        h[0].metric(
            "Success rate",
            f"{len(ok) * 100 / len(recent):.0f}%",
            help=f"Last {len(recent)} runs",
            border=True,
        )
        h[1].metric(
            "Avg run time",
            f"{ok['minutes'].mean():.0f} min" if not ok.empty else "n/a",
            border=True,
        )
        h[2].metric("Matches, last 7 days", f"{int(week):,}", border=True)
        h[3].metric(
            "Problem runs",
            int((recent["state"].isin(["failed", "interrupted"])).sum()),
            help="Failed or interrupted in the last 30 runs",
            border=True,
        )

        daily = query(
            """
            SELECT date_trunc('day', ingested_at AT TIME ZONE 'Europe/Istanbul')::date AS day,
                   count(*) AS matches
            FROM raw.matches
            WHERE ingested_at > now() - interval '30 days'
            GROUP BY 1 ORDER BY 1
            """
        )
        daily["label"] = pd.to_datetime(daily["day"]).dt.strftime("%d %b")
        st.markdown("**Matches collected per day**")
        st.altair_chart(
            alt.Chart(daily)
            .mark_bar(color=ACCENT, cornerRadiusEnd=4, width=alt.RelativeBandSize(0.7))
            .encode(
                x=alt.X("label:O", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("matches:Q", title="Matches"),
                tooltip=[
                    alt.Tooltip("label:O", title="Day"),
                    alt.Tooltip("matches:Q", title="Matches", format=",d"),
                ],
            )
            .properties(height=240),
            width="stretch",
        )

        st.markdown("**Run history**")
        table = runs.assign(
            status_label=runs["state"].map(STATUS_LABELS),
            started=runs["started_at"].dt.tz_convert("Europe/Istanbul").dt.tz_localize(None),
        )
        st.dataframe(
            table,
            hide_index=True,
            width="stretch",
            column_order=["id", "status_label", "started", "minutes", "matches_fetched", "error"],
            column_config={
                "id": st.column_config.NumberColumn("Run", format="%d"),
                "status_label": "Status",
                "started": st.column_config.DatetimeColumn("Started", format="DD MMM HH:mm"),
                "minutes": st.column_config.NumberColumn("Minutes", format="%.1f"),
                "matches_fetched": st.column_config.NumberColumn("New matches", format="%d"),
                "error": "Error",
            },
        )
