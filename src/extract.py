"""Extract: pull players and matches from the Riot API into the raw layer."""
from __future__ import annotations

import logging

from src import db
from src.riot_client import RiotClient

log = logging.getLogger(__name__)


def fetch_players(client: RiotClient, conn, limit: int) -> list[str]:
    """Store the top `limit` Challenger players and return their puuids."""
    league = client.get_challenger_league()
    entries = sorted(league["entries"], key=lambda e: e["leaguePoints"], reverse=True)[:limit]

    rows = [
        {
            "puuid": e["puuid"],
            "tier": league.get("tier"),
            "league_points": e["leaguePoints"],
            "wins": e["wins"],
            "losses": e["losses"],
        }
        for e in entries
        if e.get("puuid")
    ]
    db.upsert_players(conn, rows)
    conn.commit()
    log.info("Stored %d players", len(rows))
    return [r["puuid"] for r in rows]


def fetch_matches(client: RiotClient, conn, puuids: list[str], per_player: int) -> int:
    """Incremental load: only download matches we don't already have."""
    candidate_ids: set[str] = set()
    for puuid in puuids:
        candidate_ids.update(client.get_match_ids(puuid, count=per_player))

    already = db.existing_match_ids(conn, list(candidate_ids))
    new_ids = sorted(candidate_ids - already)
    log.info("%d match ids found, %d new", len(candidate_ids), len(new_ids))

    for i, match_id in enumerate(new_ids, 1):
        payload = client.get_match(match_id)
        if payload is None:
            continue
        db.insert_raw_match(conn, match_id, payload)
        conn.commit()  # commit each match so a crash never loses finished work
        if i % 10 == 0:
            log.info("  %d/%d matches downloaded", i, len(new_ids))
    return len(new_ids)
