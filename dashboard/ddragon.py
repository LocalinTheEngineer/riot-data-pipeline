"""Champion names and icons from Riot's Data Dragon (static game assets).

Match data uses internal champion ids ("MonkeyKing", "FiddleSticks").
Data Dragon maps them to display names ("Wukong", "Fiddlesticks") and icons.
If Data Dragon can't be reached, the dashboard falls back to the raw ids.
"""
from __future__ import annotations

import requests

DDRAGON = "https://ddragon.leagueoflegends.com"


def build_champion_index(champion_json: dict) -> dict[str, dict]:
    """Pure function: Data Dragon champion.json -> {lowercase id: {name, icon}}."""
    version = champion_json.get("version", "")
    index = {}
    for champ in champion_json.get("data", {}).values():
        image = champ.get("image", {}).get("full", f"{champ['id']}.png")
        index[champ["id"].lower()] = {
            "name": champ.get("name", champ["id"]),
            "icon": f"{DDRAGON}/cdn/{version}/img/champion/{image}",
            # Default skin splash art (not versioned on Data Dragon).
            "splash": f"{DDRAGON}/cdn/img/champion/splash/{champ['id']}_0.jpg",
        }
    return index


def lookup(index: dict[str, dict], champion_name: str) -> tuple[str, str | None]:
    """Return (display name, icon url). Case-insensitive; falls back to the raw id."""
    entry = index.get((champion_name or "").lower())
    if entry is None:
        return champion_name, None
    return entry["name"], entry["icon"]


def splash(index: dict[str, dict], champion_name: str) -> str | None:
    """Full-size splash art url for the champion's default skin, if known."""
    entry = index.get((champion_name or "").lower())
    return entry["splash"] if entry else None


def fetch_champion_index(timeout: float = 5.0) -> dict[str, dict]:
    """Download the latest champion list. Returns {} when offline."""
    try:
        versions = requests.get(f"{DDRAGON}/api/versions.json", timeout=timeout).json()
        latest = versions[0]
        data = requests.get(
            f"{DDRAGON}/cdn/{latest}/data/en_US/champion.json", timeout=timeout
        ).json()
        return build_champion_index(data)
    except (requests.RequestException, ValueError, IndexError, KeyError):
        return {}
