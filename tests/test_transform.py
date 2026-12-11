from src.transform import flatten_match

SAMPLE = {
    "info": {
        "gameDuration": 1800,
        "gameVersion": "15.24.1",
        "gameStartTimestamp": 1765400000000,
        "participants": [
            {
                "puuid": "a", "championName": "Ahri", "teamPosition": "MIDDLE", "win": True,
                "kills": 7, "deaths": 2, "assists": 9, "goldEarned": 12000,
                "totalDamageDealtToChampions": 25000, "totalMinionsKilled": 200,
                "neutralMinionsKilled": 12, "visionScore": 30,
            },
            {
                "puuid": "b", "championName": "LeeSin", "teamPosition": "", "win": False,
                "kills": 3, "deaths": 6, "assists": 4,
            },
        ],
    }
}


def test_one_row_per_participant():
    rows = flatten_match("TR1_1", SAMPLE)
    assert len(rows) == 2
    assert {r["match_id"] for r in rows} == {"TR1_1"}


def test_cs_includes_jungle_minions():
    ahri = flatten_match("TR1_1", SAMPLE)[0]
    assert ahri["cs"] == 212


def test_missing_fields_default_safely():
    lee = flatten_match("TR1_1", SAMPLE)[1]
    assert lee["team_position"] is None
    assert lee["gold_earned"] == 0
    assert lee["win"] is False
    assert lee["game_start"].year == 2025
