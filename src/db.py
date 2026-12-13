"""Database helpers. All SQL that touches the warehouse lives here or in sql/."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from src.config import DATABASE_URL

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


@contextmanager
def connect():
    with psycopg.connect(DATABASE_URL) as conn:
        yield conn


def init_schema(conn) -> None:
    conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- raw layer
def upsert_players(conn, rows: list[dict]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO raw.players (puuid, tier, league_points, wins, losses)
            VALUES (%(puuid)s, %(tier)s, %(league_points)s, %(wins)s, %(losses)s)
            ON CONFLICT (puuid) DO UPDATE SET
                tier = EXCLUDED.tier,
                league_points = EXCLUDED.league_points,
                wins = EXCLUDED.wins,
                losses = EXCLUDED.losses,
                ingested_at = now()
            """,
            rows,
        )


def existing_match_ids(conn, candidate_ids: list[str]) -> set[str]:
    if not candidate_ids:
        return set()
    rows = conn.execute(
        "SELECT match_id FROM raw.matches WHERE match_id = ANY(%s)", (candidate_ids,)
    ).fetchall()
    return {r[0] for r in rows}


def insert_raw_match(conn, match_id: str, payload: dict) -> None:
    conn.execute(
        "INSERT INTO raw.matches (match_id, payload) VALUES (%s, %s) "
        "ON CONFLICT (match_id) DO NOTHING",
        (match_id, Jsonb(payload)),
    )


def untransformed_matches(conn) -> list[tuple[str, dict]]:
    return conn.execute(
        """
        SELECT m.match_id, m.payload
        FROM raw.matches m
        WHERE NOT EXISTS (
            SELECT 1 FROM analytics.participants p WHERE p.match_id = m.match_id
        )
        """
    ).fetchall()


# ---------------------------------------------------------- analytics layer
def insert_participants(conn, rows: list[dict]) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO analytics.participants (
                match_id, puuid, champion_name, team_position, win,
                kills, deaths, assists, gold_earned, damage_to_champions,
                cs, vision_score, game_duration_s, game_version, game_start
            ) VALUES (
                %(match_id)s, %(puuid)s, %(champion_name)s, %(team_position)s, %(win)s,
                %(kills)s, %(deaths)s, %(assists)s, %(gold_earned)s, %(damage_to_champions)s,
                %(cs)s, %(vision_score)s, %(game_duration_s)s, %(game_version)s, %(game_start)s
            )
            ON CONFLICT (match_id, puuid) DO NOTHING
            """,
            rows,
        )


# ------------------------------------------------------------ run logging
def start_run(conn) -> int:
    return conn.execute(
        "INSERT INTO pipeline_runs (status) VALUES ('running') RETURNING id"
    ).fetchone()[0]


def finish_run(conn, run_id: int, status: str, matches: int, error: str | None = None) -> None:
    conn.execute(
        """
        UPDATE pipeline_runs
        SET finished_at = now(), status = %s, matches_fetched = %s, error = %s
        WHERE id = %s
        """,
        (status, matches, error, run_id),
    )


def matches_ingested_today(conn) -> int:
    """Matches stored since local midnight (Europe/Istanbul)."""
    return conn.execute(
        """
        SELECT count(*) FROM raw.matches
        WHERE ingested_at >= date_trunc('day', now() AT TIME ZONE 'Europe/Istanbul')
                             AT TIME ZONE 'Europe/Istanbul'
        """
    ).fetchone()[0]
