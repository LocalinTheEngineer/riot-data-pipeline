"""One-off maintenance tasks.

    python -m src.maintenance slim    # trim matches stored before slimming existed
    python -m src.maintenance size    # show how much disk the warehouse uses
"""
from __future__ import annotations

import sys

import psycopg
from psycopg.types.json import Jsonb

from src.config import DATABASE_URL
from src.slim import DROP_PARTICIPANT_KEYS, slim_match


def size() -> None:
    with psycopg.connect(DATABASE_URL) as conn:
        rows = conn.execute(
            """
            SELECT 'raw.matches', pg_size_pretty(pg_total_relation_size('raw.matches')),
                   (SELECT count(*) FROM raw.matches)
            UNION ALL
            SELECT 'analytics.participants', pg_size_pretty(pg_total_relation_size('analytics.participants')),
                   (SELECT count(*) FROM analytics.participants)
            UNION ALL
            SELECT 'whole database', pg_size_pretty(pg_database_size(current_database())), NULL
            """
        ).fetchall()
    for name, pretty, n in rows:
        print(f"{name:<24} {pretty:>10}" + (f"   {n:,} rows" if n is not None else ""))


def slim_existing(batch: int = 200) -> None:
    has_bulky = " OR ".join(
        f"jsonb_path_exists(payload, '$.info.participants[*].{k}')" for k in DROP_PARTICIPANT_KEYS
    )
    total = 0
    with psycopg.connect(DATABASE_URL) as conn:
        while True:
            rows = conn.execute(
                f"SELECT match_id, payload FROM raw.matches WHERE {has_bulky} LIMIT %s", (batch,)
            ).fetchall()
            if not rows:
                break
            with conn.cursor() as cur:
                cur.executemany(
                    "UPDATE raw.matches SET payload = %s WHERE match_id = %s",
                    [(Jsonb(slim_match(p)), mid) for mid, p in rows],
                )
            conn.commit()
            total += len(rows)
            print(f"  slimmed {total:,} matches")
    print("Reclaiming disk space (VACUUM FULL)...")
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        conn.execute("VACUUM FULL raw.matches")
    print(f"Done: {total:,} matches slimmed.")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command == "slim":
        size(); slim_existing(); size()
    elif command == "size":
        size()
    else:
        print(__doc__)
