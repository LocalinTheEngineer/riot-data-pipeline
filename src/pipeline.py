"""Entry point.

Small test run:
    python -m src.pipeline --players 5 --matches-per-player 5

Nightly run (defaults):
    python -m src.pipeline
"""
from __future__ import annotations

import argparse
import logging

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
    parser.add_argument("--players", type=int, default=300, help="max players per run")
    parser.add_argument("--matches-per-player", type=int, default=20)
    parser.add_argument(
        "--max-new-matches",
        type=int,
        default=1500,
        help="cap on new match downloads per run, keeps run time predictable",
    )
    args = parser.parse_args()
    args.tiers = [t.strip().lower() for t in args.tiers.split(",") if t.strip()]
    bad = [t for t in args.tiers if t not in APEX_TIERS]
    if bad:
        parser.error(f"unknown tier(s): {', '.join(bad)}; choose from {', '.join(APEX_TIERS)}")
    return args


def main() -> None:
    args = parse_args()
    client = RiotClient(config.RIOT_API_KEY, config.RIOT_PLATFORM, config.RIOT_REGION)

    with db.connect() as conn:
        db.init_schema(conn)
        conn.commit()
        run_id = db.start_run(conn)
        conn.commit()
        try:
            puuids = fetch_players(client, conn, args.players, args.tiers)
            fetched = fetch_matches(
                client, conn, puuids, args.matches_per_player, args.max_new_matches
            )
            run_transform(conn)
            db.finish_run(conn, run_id, "success", fetched)
            conn.commit()
            log.info("Run %d finished: %d new matches", run_id, fetched)
        except Exception as exc:
            conn.rollback()
            db.finish_run(conn, run_id, "failed", 0, str(exc))
            conn.commit()
            log.exception("Run %d failed", run_id)
            raise


if __name__ == "__main__":
    main()
