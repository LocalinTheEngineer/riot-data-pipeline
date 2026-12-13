"""Entry point.

Small test run:
    python -m src.pipeline --players 5 --matches-per-player 5

Single run with defaults:
    python -m src.pipeline

Continuous collection (what the scheduled task uses):
    python -m src.pipeline --loop
"""
from __future__ import annotations

import argparse
import logging
import time

from src import config, db
from src.extract import fetch_matches, fetch_players
from src.riot_client import APEX_TIERS, RiotClient
from src.transform import run_transform

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("pipeline")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Riot match data ETL pipeline")
    parser.add_argument(
        "--tiers",
        default="challenger,grandmaster,master",
        help="comma-separated apex tiers to collect (default: all three)",
    )
    parser.add_argument("--players", type=int, default=2000, help="max players per run")
    parser.add_argument("--matches-per-player", type=int, default=20)
    parser.add_argument(
        "--max-new-matches",
        type=int,
        default=3000,
        help="cap on new match downloads per run, keeps run time predictable (~1 hour)",
    )
    parser.add_argument(
        "--loop",
        action="store_true",
        help="keep running back to back until the daily cap is reached",
    )
    parser.add_argument(
        "--daily-cap",
        type=int,
        default=20000,
        help="stop for the day after this many new matches (limits bandwidth and disk)",
    )
    parser.add_argument(
        "--idle-minutes",
        type=int,
        default=30,
        help="in --loop mode, wait this long when a run finds almost nothing new",
    )
    args = parser.parse_args()
    args.tiers = [t.strip().lower() for t in args.tiers.split(",") if t.strip()]
    bad = [t for t in args.tiers if t not in APEX_TIERS]
    if bad:
        parser.error(f"unknown tier(s): {', '.join(bad)}; choose from {', '.join(APEX_TIERS)}")
    return args


def run_once(client: RiotClient, args: argparse.Namespace, max_new: int) -> int:
    """One full pass: players -> new matches -> transform. Returns matches downloaded."""
    with db.connect() as conn:
        db.init_schema(conn)
        conn.commit()
        run_id = db.start_run(conn)
        conn.commit()
        try:
            puuids = fetch_players(client, conn, args.players, args.tiers)
            fetched = fetch_matches(client, conn, puuids, args.matches_per_player, max_new)
            run_transform(conn)
            db.finish_run(conn, run_id, "success", fetched)
            conn.commit()
            log.info("Run %d finished: %d new matches", run_id, fetched)
            return fetched
        except Exception as exc:
            conn.rollback()
            db.finish_run(conn, run_id, "failed", 0, str(exc))
            conn.commit()
            log.exception("Run %d failed", run_id)
            raise


def remaining_today(cap: int) -> int:
    with db.connect() as conn:
        return cap - db.matches_ingested_today(conn)


def main() -> None:
    args = parse_args()
    client = RiotClient(config.RIOT_API_KEY, config.RIOT_PLATFORM, config.RIOT_REGION)

    while True:
        left = remaining_today(args.daily_cap)
        if left <= 0:
            log.info("Daily cap of %d matches reached, stopping until tomorrow", args.daily_cap)
            return
        # In loop mode a pass drains the whole backlog (up to the daily cap) instead of
        # re-scanning every player after each 3,000 matches.
        budget = left if args.loop else min(args.max_new_matches, left)
        try:
            fetched = run_once(client, args, budget)
        except PermissionError:
            raise  # bad or expired API key: retrying won't help
        except Exception:
            if not args.loop:
                raise
            log.warning("Run failed, retrying in 5 minutes")
            time.sleep(5 * 60)
            continue
        if not args.loop:
            return
        if fetched < 50:
            log.info("Few new matches, sleeping %d minutes", args.idle_minutes)
            time.sleep(args.idle_minutes * 60)


if __name__ == "__main__":
    main()
