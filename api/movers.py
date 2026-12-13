"""Patch-over-patch movers: which champions gained or lost the most win rate."""
from __future__ import annotations


def compute_movers(rows: list[dict], before: str, after: str, min_games: int, limit: int = 8) -> dict:
    """Pure function.

    rows: [{"id", "patch", "games", "win_rate", "pick_rate"}] for the two patches.
    A champion is only compared when it has at least `min_games` in BOTH patches,
    otherwise small samples would dominate the list.
    """
    by_champ: dict[str, dict] = {}
    for r in rows:
        by_champ.setdefault(r["id"], {})[r["patch"]] = r

    changes = []
    for champ, patches in by_champ.items():
        b, a = patches.get(before), patches.get(after)
        if not b or not a or b["games"] < min_games or a["games"] < min_games:
            continue
        changes.append({
            "id": champ,
            "win_rate_before": b["win_rate"],
            "win_rate_after": a["win_rate"],
            "delta": round(a["win_rate"] - b["win_rate"], 2),
            "pick_rate_before": b["pick_rate"],
            "pick_rate_after": a["pick_rate"],
            "games_before": b["games"],
            "games_after": a["games"],
        })

    rising = sorted((c for c in changes if c["delta"] > 0), key=lambda c: -c["delta"])[:limit]
    falling = sorted((c for c in changes if c["delta"] < 0), key=lambda c: c["delta"])[:limit]
    return {"before": before, "after": after, "compared": len(changes), "rising": rising, "falling": falling}
