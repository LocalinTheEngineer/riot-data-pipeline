"""Pure helpers for the champion filters (no web framework, easy to unit test)."""
from __future__ import annotations

ROLE_LABELS = {
    "TOP": "Top",
    "JUNGLE": "Jungle",
    "MIDDLE": "Mid",
    "BOTTOM": "ADC",
    "UTILITY": "Support",
}

TIERS = ["Challenger", "Grandmaster", "Master"]

# "15.24.715.5678" -> "15.24"
PATCH_SQL = "split_part(p.game_version, '.', 1) || '.' || split_part(p.game_version, '.', 2)"


def patch_sort_key(patch: str) -> tuple[int, ...]:
    """'15.9' sorts before '15.10' (numeric, not alphabetical)."""
    try:
        return tuple(int(x) for x in patch.split("."))
    except ValueError:
        return (0,)


def build_where(
    patches: list[str] | None = None,
    roles: list[str] | None = None,
    tier: str | None = None,
) -> tuple[str, list]:
    """Return a SQL WHERE clause and its parameters.

    Expects the query to alias analytics.participants as `p` and
    LEFT JOIN raw.players as `pl`. Empty filters mean "everything".
    `tier` restricts to tracked players of that apex tier.
    """
    clauses: list[str] = ["TRUE"]
    params: list = []
    if patches:
        clauses.append(f"{PATCH_SQL} = ANY(%s)")
        params.append(list(patches))
    if roles:
        clauses.append("p.team_position = ANY(%s)")
        params.append(list(roles))
    if tier:
        clauses.append("pl.tier = %s")
        params.append(tier.upper())
    return " AND ".join(clauses), params
