from src.slim import slim_match


def test_drops_bulky_keys_and_keeps_the_rest():
    payload = {
        "metadata": {"matchId": "TR1_1"},
        "info": {
            "gameDuration": 1800,
            "participants": [
                {"puuid": "a", "championName": "Ahri", "challenges": {"kda": 3}, "missions": {"x": 1}, "perks": {}},
                {"puuid": "b", "championName": "Zed"},
            ],
        },
    }
    slim = slim_match(payload)
    first = slim["info"]["participants"][0]
    assert "challenges" not in first and "missions" not in first
    assert first["perks"] == {} and first["championName"] == "Ahri"
    assert slim["metadata"] == {"matchId": "TR1_1"}
    # the original is untouched
    assert "challenges" in payload["info"]["participants"][0]
