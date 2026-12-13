"""FastAPI app: JSON API under /api, web frontend served from /.

Run:  python -m uvicorn api.main:app --reload
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated, Iterator

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from api import queries
from api.movers import compute_movers
from dashboard.ddragon import fetch_champion_index, lookup, splash
from dashboard.filters import ROLE_LABELS, TIERS, patch_sort_key
from src.config import DATABASE_URL

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(
    title="Apex Meta Tracker API",
    description="Champion statistics and pipeline health from the Riot match warehouse.",
    version="1.0.0",
)


def get_conn() -> Iterator[psycopg.Connection]:
    with psycopg.connect(DATABASE_URL) as conn:
        yield conn


Conn = Annotated[psycopg.Connection, Depends(get_conn)]

# Data Dragon champion index: refreshed daily; after a failed download,
# retried at most every 10 minutes instead of on every request.
_index: dict = {"data": {}, "checked_at": 0.0}
INDEX_TTL, RETRY_AFTER = 24 * 3600, 600


def champion_index() -> dict:
    age = time.time() - _index["checked_at"]
    if age > (INDEX_TTL if _index["data"] else RETRY_AFTER):
        _index["checked_at"] = time.time()
        data = fetch_champion_index()
        if data:
            _index["data"] = data
    return _index["data"]


def with_champion_info(row: dict) -> dict:
    index = champion_index()
    name, icon = lookup(index, row["id"])
    return {**row, "name": name, "icon": icon, "splash": splash(index, row["id"])}


class Filters:
    """Query-string filters shared by the champion endpoints."""

    def __init__(
        self,
        patch: Annotated[list[str], Query(description="e.g. 15.24, repeatable")] = [],  # noqa: B006
        role: Annotated[list[str], Query(description="TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY")] = [],  # noqa: B006
        tier: Annotated[str | None, Query(description="Challenger, Grandmaster or Master")] = None,
    ):
        bad_roles = [r for r in role if r not in ROLE_LABELS]
        if bad_roles:
            raise HTTPException(422, f"Unknown role(s): {bad_roles}")
        if tier and tier.capitalize() not in TIERS:
            raise HTTPException(422, f"Unknown tier: {tier}")
        self.patches, self.roles = patch, role
        self.tier = tier.capitalize() if tier else None


F = Annotated[Filters, Depends()]


@app.get("/api/summary")
def get_summary(conn: Conn) -> dict:
    return queries.summary(conn)


@app.get("/api/meta")
def get_meta(conn: Conn) -> dict:
    """Options for the filter controls."""
    return {
        "patches": queries.patches(conn),
        "roles": [{"id": k, "label": v} for k, v in ROLE_LABELS.items()],
        "tiers": TIERS,
    }


@app.get("/api/champions")
def get_champions(conn: Conn, f: F, min_games: int = 1) -> dict:
    data = queries.champion_stats(conn, f.patches, f.roles, f.tier)
    data["champions"] = [
        with_champion_info(r) for r in data["champions"] if r["games"] >= min_games
    ]
    return data


@app.get("/api/champions/{champion_id}")
def get_champion(champion_id: str, conn: Conn, f: F) -> dict:
    data = queries.champion_detail(conn, champion_id, f.patches, f.roles, f.tier)
    if data is None:
        raise HTTPException(404, f"No games for {champion_id} with these filters")
    by_patch = queries.champion_stats_by_patch(conn, f.patches, f.roles, f.tier)
    data["by_patch"] = sorted(
        (r for r in by_patch if r["id"] == champion_id),
        key=lambda r: patch_sort_key(r["patch"]),
        reverse=True,
    )
    return with_champion_info(data)


@app.get("/api/movers")
def get_movers(conn: Conn, f: F, min_games: int = 15) -> dict:
    """Biggest win rate changes between the two most recent patches.

    Role and tier filters apply; the patch filter is ignored because this
    endpoint compares patches by definition.
    """
    patches = queries.patches(conn)
    if len(patches) < 2:
        return {"before": None, "after": patches[0] if patches else None,
                "compared": 0, "rising": [], "falling": []}
    after, before = patches[0], patches[1]
    rows = queries.champion_stats_by_patch(conn, [before, after], f.roles, f.tier)
    data = compute_movers(rows, before, after, min_games)
    data["rising"] = [with_champion_info(r) for r in data["rising"]]
    data["falling"] = [with_champion_info(r) for r in data["falling"]]
    return data


@app.get("/api/pipeline")
def get_pipeline(conn: Conn) -> dict:
    return queries.pipeline_health(conn)


# The web frontend (added in the next step) is served from the same server.
if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
