"""All read queries used by the API. Each function takes an open psycopg connection."""
from __future__ import annotations

from datetime import datetime, timezone

from psycopg.rows import dict_row

from dashboard.filters import PATCH_SQL, ROLE_LABELS, build_where, patch_sort_key
from dashboard.health import duration_minutes, run_state

FROM_FILTERED = """
    FROM analytics.participants p
    LEFT JOIN raw.players pl ON pl.puuid = p.puuid
"""


def _rows(conn, sql: str, params: list | None = None) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def summary(conn) -> dict:
    row = _rows(
        conn,
        """
        SELECT (SELECT count(*) FROM raw.matches)                                 AS matches,
               (SELECT count(*) FROM raw.players)                                 AS players,
               (SELECT count(DISTINCT champion_name) FROM analytics.participants) AS champions,
               (SELECT max(finished_at) FROM pipeline_runs WHERE status = 'success') AS last_run
        """,
    )[0]
    return row


def patches(conn) -> list[str]:
    rows = _rows(
        conn,
        f"SELECT DISTINCT {PATCH_SQL} AS patch FROM analytics.participants p "
        "WHERE p.game_version IS NOT NULL",
    )
    return sorted((r["patch"] for r in rows), key=patch_sort_key, reverse=True)


def champion_stats(conn, patches_: list[str], roles: list[str], tier: str | None) -> dict:
    where, params = build_where(patches_, roles, tier)
    total = _rows(
        conn, f"SELECT count(DISTINCT p.match_id) AS n {FROM_FILTERED} WHERE {where}", params
    )[0]["n"]
    rows = _rows(
        conn,
        f"""
        SELECT p.champion_name                                                  AS id,
               count(*)                                                         AS games,
               round(avg(p.win::int) * 100, 2)::float                           AS win_rate,
               round(avg((p.kills + p.assists)::numeric / greatest(p.deaths, 1)), 2)::float AS kda
        {FROM_FILTERED}
        WHERE {where}
        GROUP BY p.champion_name
        ORDER BY games DESC
        """,
        params,
    )
    for r in rows:
        r["pick_rate"] = round(r["games"] * 100 / total, 2) if total else 0.0
    return {"total_matches": total, "total_picks": sum(r["games"] for r in rows), "champions": rows}


def champion_detail(conn, champion: str, patches_: list[str], roles: list[str], tier: str | None) -> dict | None:
    where, params = build_where(patches_, roles, tier)
    base = [*params, champion]
    total = _rows(
        conn, f"SELECT count(DISTINCT p.match_id) AS n {FROM_FILTERED} WHERE {where}", params
    )[0]["n"]
    stats = _rows(
        conn,
        f"""
        SELECT count(*)                                                      AS games,
               (avg(p.win::int) * 100)::float                                AS win_rate,
               avg((p.kills + p.assists)::numeric / greatest(p.deaths, 1))::float AS kda,
               avg(p.kills)::float AS kills, avg(p.deaths)::float AS deaths,
               avg(p.assists)::float AS assists,
               avg(p.cs * 60.0 / nullif(p.game_duration_s, 0))::float       AS cs_min,
               avg(p.damage_to_champions)::float                             AS damage,
               avg(p.gold_earned)::float                                     AS gold,
               avg(p.vision_score)::float                                    AS vision
        {FROM_FILTERED}
        WHERE {where} AND p.champion_name = %s
        """,
        base,
    )[0]
    if not stats["games"]:
        return None
    stats["pick_rate"] = stats["games"] * 100 / total if total else 0.0

    role_rows = _rows(
        conn,
        f"""
        SELECT coalesce(p.team_position, '') AS role, count(*) AS games,
               (avg(p.win::int) * 100)::float AS win_rate
        {FROM_FILTERED}
        WHERE {where} AND p.champion_name = %s
        GROUP BY 1
        """,
        base,
    )
    order = list(ROLE_LABELS)
    role_rows.sort(key=lambda r: order.index(r["role"]) if r["role"] in order else 99)
    for r in role_rows:
        r["label"] = ROLE_LABELS.get(r["role"], "Other")
        r["share"] = r["games"] * 100 / stats["games"]

    length_rows = _rows(
        conn,
        f"""
        SELECT CASE WHEN p.game_duration_s < 1500 THEN 0
                    WHEN p.game_duration_s < 1800 THEN 1
                    WHEN p.game_duration_s < 2100 THEN 2
                    ELSE 3 END                           AS bucket,
               count(*)                                  AS games,
               (avg(p.win::int) * 100)::float            AS win_rate
        {FROM_FILTERED}
        WHERE {where} AND p.champion_name = %s
        GROUP BY 1 ORDER BY 1
        """,
        base,
    )
    labels = ["< 25 min", "25-30 min", "30-35 min", "35+ min"]
    for r in length_rows:
        r["label"] = labels[r.pop("bucket")]

    return {"id": champion, **stats, "roles": role_rows, "by_length": length_rows}


def pipeline_health(conn, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    runs = _rows(
        conn,
        """
        SELECT id, started_at, finished_at, status, matches_fetched, error
        FROM pipeline_runs ORDER BY id DESC LIMIT 50
        """,
    )
    for r in runs:
        r["state"] = run_state(r["status"], r["started_at"], r["finished_at"], now)
        r["minutes"] = duration_minutes(r["started_at"], r["finished_at"])

    recent = runs[:30]
    ok = [r for r in recent if r["state"] == "success"]
    daily = _rows(
        conn,
        """
        SELECT (date_trunc('day', ingested_at AT TIME ZONE 'Europe/Istanbul'))::date AS day,
               count(*) AS matches
        FROM raw.matches
        WHERE ingested_at > now() - interval '30 days'
        GROUP BY 1 ORDER BY 1
        """,
    )
    week = _rows(
        conn, "SELECT count(*) AS n FROM raw.matches WHERE ingested_at > now() - interval '7 days'"
    )[0]["n"]
    return {
        "success_rate": len(ok) * 100 / len(recent) if recent else None,
        "avg_minutes": sum(r["minutes"] for r in ok) / len(ok) if ok else None,
        "matches_7d": week,
        "problem_runs": sum(r["state"] in ("failed", "interrupted") for r in recent),
        "daily": daily,
        "runs": runs,
    }


def champion_stats_by_patch(conn, patches_: list[str], roles: list[str], tier: str | None) -> list[dict]:
    """Games, win rate and pick rate per champion per patch (for the given patches)."""
    where, params = build_where(patches_, roles, tier)
    rows = _rows(
        conn,
        f"""
        WITH filtered AS (
            SELECT {PATCH_SQL} AS patch, p.*
            {FROM_FILTERED}
            WHERE {where}
        ),
        totals AS (SELECT patch, count(DISTINCT match_id) AS matches FROM filtered GROUP BY patch)
        SELECT f.champion_name AS id, f.patch,
               count(*)                                        AS games,
               (avg(f.win::int) * 100)::float                  AS win_rate,
               (count(*) * 100.0 / max(t.matches))::float      AS pick_rate
        FROM filtered f JOIN totals t USING (patch)
        GROUP BY f.champion_name, f.patch
        """,
        params,
    )
    return rows
