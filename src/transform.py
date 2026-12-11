"""Transform: flatten raw match JSON into analytics.participants rows."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from src import db

log = logging.getLogger(__name__)


def flatten_match(match_id: str, payload: dict) -> list[dict]:
    """Pure function: one raw match -> one row per player. Easy to unit test."""
    info = payload["info"]
    start_ms = info.get("gameStartTimestamp")
    game_start = (
        datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc) if start_ms else None
    )

    rows = []
    for p in info["participants"]:
        rows.append(
            {
                "match_id": match_id,
                "puuid": p["puuid"],
                "champion_name": p["championName"],
                "team_position": p.get("teamPosition") or None,
                "win": bool(p["win"]),
                "kills": p.get("kills", 0),
                "deaths": p.get("deaths", 0),
                "assists": p.get("assists", 0),
                "gold_earned": p.get("goldEarned", 0),
                "damage_to_champions": p.get("totalDamageDealtToChampions", 0),
                "cs": p.get("totalMinionsKilled", 0) + p.get("neutralMinionsKilled", 0),
                "vision_score": p.get("visionScore", 0),
                "game_duration_s": info.get("gameDuration"),
                "game_version": info.get("gameVersion"),
                "game_start": game_start,
            }
        )
    return rows


def run_transform(conn) -> int:
    pending = db.untransformed_matches(conn)
    total = 0
    for match_id, payload in pending:
        rows = flatten_match(match_id, payload)
        db.insert_participants(conn, rows)
        total += len(rows)
    conn.commit()
    log.info("Transformed %d matches into %d participant rows", len(pending), total)
    return len(pending)
