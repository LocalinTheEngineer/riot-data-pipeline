"""API tests against a throwaway `riot_test` database on the same Postgres server.

The real warehouse is never touched. Skipped when no Postgres is reachable.
"""
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb

from src.config import DATABASE_URL

TEST_DB = "riot_test"


def _url_for(dbname: str) -> str:
    params = conninfo_to_dict(DATABASE_URL)
    params["dbname"] = dbname
    return make_conninfo(**params)


def _server_available() -> bool:
    try:
        psycopg.connect(_url_for("postgres"), connect_timeout=2).close()
        return True
    except psycopg.OperationalError:
        return False


pytestmark = pytest.mark.skipif(not _server_available(), reason="no Postgres server reachable")


def _participant(puuid, champ, role, win, kills=5, deaths=2, assists=7):
    return {
        "puuid": puuid, "championName": champ, "teamPosition": role, "win": win,
        "kills": kills, "deaths": deaths, "assists": assists, "goldEarned": 10000,
        "totalDamageDealtToChampions": 20000, "totalMinionsKilled": 150,
        "neutralMinionsKilled": 10, "visionScore": 20,
    }


def _seed(conn):
    from src import db
    from src.transform import run_transform

    db.init_schema(conn)
    db.upsert_players(conn, [
        {"puuid": "gm1", "tier": "GRANDMASTER", "league_points": 900, "wins": 50, "losses": 40},
    ])
    matches = {
        # match id: (game version, duration s, participants)
        "TR1_1": ("15.24.1.1", 1400, [
            _participant("gm1", "Ahri", "MIDDLE", True), _participant("a", "Zed", "MIDDLE", False),
        ]),
        "TR1_2": ("15.24.1.1", 2200, [
            _participant("b", "Ahri", "MIDDLE", False), _participant("gm1", "Zed", "MIDDLE", True),
        ]),
        "TR1_3": ("15.23.1.1", 1700, [
            _participant("c", "Ahri", "TOP", True), _participant("d", "MonkeyKing", "JUNGLE", False),
        ]),
    }
    for mid, (ver, dur, parts) in matches.items():
        payload = {"info": {"gameVersion": ver, "gameDuration": dur,
                            "gameStartTimestamp": 1765400000000, "participants": parts}}
        db.insert_raw_match(conn, mid, payload)
    run_transform(conn)
    now = datetime.now(timezone.utc)
    conn.execute(
        "INSERT INTO pipeline_runs (started_at, finished_at, status, matches_fetched) VALUES "
        "(%s, %s, 'success', 3), (%s, NULL, 'running', 0)",
        (now - timedelta(minutes=30), now - timedelta(minutes=10), now - timedelta(hours=5)),
    )
    conn.commit()


@pytest.fixture()
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from api import main

    with psycopg.connect(_url_for("postgres"), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DB}")
    with psycopg.connect(_url_for(TEST_DB)) as conn:
        _seed(conn)

    def test_conn():
        with psycopg.connect(_url_for(TEST_DB)) as conn:
            yield conn

    main.app.dependency_overrides[main.get_conn] = test_conn
    monkeypatch.setattr(main, "champion_index", lambda: {})  # no network in tests
    yield TestClient(main.app)
    main.app.dependency_overrides.clear()


def test_summary(client):
    body = client.get("/api/summary").json()
    assert body["matches"] == 3
    assert body["players"] == 1
    assert body["champions"] == 3


def test_meta_lists_patches_newest_first(client):
    body = client.get("/api/meta").json()
    assert body["patches"] == ["15.24", "15.23"]
    assert "Grandmaster" in body["tiers"]


def test_champions_pick_and_win_rate(client):
    body = client.get("/api/champions").json()
    ahri = next(c for c in body["champions"] if c["id"] == "Ahri")
    assert body["total_matches"] == 3
    assert ahri["games"] == 3
    assert ahri["pick_rate"] == 100.0
    assert ahri["win_rate"] == pytest.approx(66.67, abs=0.01)


def test_champion_filters(client):
    body = client.get("/api/champions", params={"patch": "15.24", "role": "MIDDLE"}).json()
    assert body["total_matches"] == 2
    assert {c["id"] for c in body["champions"]} == {"Ahri", "Zed"}

    gm = client.get("/api/champions", params={"tier": "grandmaster"}).json()
    assert {c["id"] for c in gm["champions"]} == {"Ahri", "Zed"}
    assert all(c["win_rate"] == 100.0 for c in gm["champions"])


def test_invalid_filter_is_rejected(client):
    assert client.get("/api/champions", params={"role": "CARRY"}).status_code == 422
    assert client.get("/api/champions", params={"tier": "Iron"}).status_code == 422


def test_champion_detail(client):
    body = client.get("/api/champions/Ahri").json()
    assert body["games"] == 3
    assert [r["label"] for r in body["roles"]] == ["Top", "Mid"]
    assert [b["label"] for b in body["by_length"]] == ["< 25 min", "25-30 min", "35+ min"]
    assert [p["patch"] for p in body["by_patch"]] == ["15.24", "15.23"]


def test_unknown_champion_is_404(client):
    assert client.get("/api/champions/Nobody").status_code == 404


def test_pipeline_health_marks_stale_run_interrupted(client):
    body = client.get("/api/pipeline").json()
    states = {r["state"] for r in body["runs"]}
    assert states == {"success", "interrupted"}
    assert body["problem_runs"] == 1
    assert body["success_rate"] == 50.0


def test_movers_compare_latest_two_patches(client):
    body = client.get("/api/movers", params={"min_games": 1}).json()
    assert (body["before"], body["after"]) == ("15.23", "15.24")
    # Ahri: 1 win of 1 in 15.23 -> 1 win of 2 in 15.24
    ahri = next(c for c in body["falling"] if c["id"] == "Ahri")
    assert ahri["win_rate_before"] == 100.0 and ahri["win_rate_after"] == 50.0
