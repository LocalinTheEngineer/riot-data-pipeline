"""Extract: pull players and matches from the Riot API into the raw layer."""
from __future__ import annotations

import logging

from src import db
from src.riot_client import APEX_TIERS, RiotClient
from src.slim import slim_match

log = logging.getLogger(__name__)


def select_players(leagues: dict[str, dict], limit: int) -> list[dict]:
    """Pure function: merge league lists, best tier first, then by LP.

    `leagues` maps tier name ('challenger', ...) to the league-v4 response.
    """
    rows = []
    for tier in APEX_TIERS:
        league = leagues.get(tier)
        if not league:
            continue
        entries = sorted(league.get("entries", []), key=lambda e: e["leaguePoints"], reverse=True)
        for e in entries:
            if not e.get("puuid"):
                continue
            rows.append(
                {
                    "puuid": e["puuid"],
                    "tier": league.get("tier", tier.upper()),
                    "league_points": e["leaguePoints"],
                    "wins": e["wins"],
                    "losses": e["losses"],
                }
            )
    return rows[:limit]


def fetch_players(client: RiotClient, conn, limit: int, tiers: list[str] | None = None) -> list[str]:
    """Store the top `limit` players across the given apex tiers and return their puuids."""
    tiers = tiers or ["challenger"]
    leagues = {tier: client.get_league(tier) for tier in tiers}
    for tier, league in leagues.items():
        log.info("%s: %d players in league", tier, len(league.get("entries", [])))

    rows = select_players(leagues, limit)
    db.upsert_players(conn, rows)
    conn.commit()
    log.info("Stored %d players", len(rows))
    return [r["puuid"] for r in rows]


def fetch_matches(
    client: RiotClient,
    conn,
    puuids: list[str],
    per_player: int,
    max_new: int | None = None,
) -> int:
    """Incremental load: only download matches we don't already have.

    `max_new` caps how many new matches one run downloads, so a single run
    has a predictable duration (each match detail costs one API request).
    """
    candidate_ids: set[str] = set()
    for i, puuid in enumerate(puuids, 1):
        candidate_ids.update(client.get_match_ids(puuid, count=per_player))
        if i % 25 == 0:
            log.info("  match ids collected for %d/%d players", i, len(puuids))

    already = db.existing_match_ids(conn, list(candidate_ids))
    new_ids = sorted(candidate_ids - already, reverse=True)  # newest ids first
    log.info("%d match ids found, %d new", len(candidate_ids), len(new_ids))
    if max_new is not None and len(new_ids) > max_new:
        log.info("Capping this run at %d new matches (rest next run)", max_new)
        new_ids = new_ids[:max_new]

    downloaded = 0
    for i, match_id in enumerate(new_ids, 1):
        payload = client.get_match(match_id)
        if payload is None:
            continue
        db.insert_raw_match(conn, match_id, slim_match(payload))
        conn.commit()  # commit each match so a crash never loses finished work
        downloaded += 1
        if i % 25 == 0:
            log.info("  %d/%d matches downloaded", i, len(new_ids))
    return downloaded
