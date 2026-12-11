"""Entry point: python -m src.pipeline --players 20 --matches-per-player 10"""
from __future__ import annotations

import argparse
import logging

from src import config, db
from src.extract import fetch_matches, fetch_players
from src.riot_client import RiotClient
from src.transform import run_transform

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("pipeline")


def main() -> None:
    parser = argparse.ArgumentParser(description="Riot match data ETL pipeline")
    parser.add_argument("--players", type=int, default=20, help="top N challenger players")
    parser.add_argument("--matches-per-player", type=int, default=10)
    args = parser.parse_args()

    client = RiotClient(config.RIOT_API_KEY, config.RIOT_PLATFORM, config.RIOT_REGION)

    with db.connect() as conn:
        db.init_schema(conn)
        conn.commit()
        run_id = db.start_run(conn)
        conn.commit()
        try:
            puuids = fetch_players(client, conn, args.players)
            fetched = fetch_matches(client, conn, puuids, args.matches_per_player)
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
