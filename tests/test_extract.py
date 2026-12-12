from src.extract import select_players


def league(tier, lps):
    return {
        "tier": tier,
        "entries": [
            {"puuid": f"{tier}-{lp}", "leaguePoints": lp, "wins": 10, "losses": 5} for lp in lps
        ],
    }


def test_higher_tier_comes_first_even_with_lower_lp():
    leagues = {
        "master": league("MASTER", [900]),
        "challenger": league("CHALLENGER", [500, 1200]),
    }
    rows = select_players(leagues, limit=10)
    assert [r["puuid"] for r in rows] == ["CHALLENGER-1200", "CHALLENGER-500", "MASTER-900"]


def test_limit_and_missing_puuid():
    leagues = {"challenger": league("CHALLENGER", [3, 2, 1])}
    leagues["challenger"]["entries"].append({"leaguePoints": 99, "wins": 1, "losses": 1})
    rows = select_players(leagues, limit=2)
    assert len(rows) == 2
    assert all(r["puuid"] for r in rows)
