from api.movers import compute_movers


def row(champ, patch, games, wr, pr=5.0):
    return {"id": champ, "patch": patch, "games": games, "win_rate": wr, "pick_rate": pr}


ROWS = [
    row("Ahri", "16.23", 100, 48.0), row("Ahri", "16.24", 120, 53.5),   # buffed
    row("Zed", "16.23", 90, 52.0), row("Zed", "16.24", 80, 47.0),       # nerfed
    row("Jax", "16.23", 100, 50.0), row("Jax", "16.24", 100, 51.0),     # small rise
    row("Rare", "16.23", 5, 30.0), row("Rare", "16.24", 200, 60.0),     # too few games before
    row("New", "16.24", 150, 55.0),                                     # only in one patch
]


def test_rising_and_falling_sorted_by_size():
    m = compute_movers(ROWS, "16.23", "16.24", min_games=20)
    assert [c["id"] for c in m["rising"]] == ["Ahri", "Jax"]
    assert [c["id"] for c in m["falling"]] == ["Zed"]
    assert m["rising"][0]["delta"] == 5.5


def test_small_samples_and_missing_patch_are_excluded():
    m = compute_movers(ROWS, "16.23", "16.24", min_games=20)
    assert m["compared"] == 3
    ids = {c["id"] for c in m["rising"] + m["falling"]}
    assert "Rare" not in ids and "New" not in ids


def test_limit():
    m = compute_movers(ROWS, "16.23", "16.24", min_games=1, limit=1)
    assert len(m["rising"]) == 1 and len(m["falling"]) == 1
