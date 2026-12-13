"""Trim bulky, unused parts of a match-v5 payload before it is stored.

Each participant carries `challenges` (100+ achievement counters) and
`missions`, which make up a large share of a match's size and are not used
by the warehouse. Everything else is kept, so the raw layer can still be
replayed into new analytics columns later.
"""
from __future__ import annotations

import copy

DROP_PARTICIPANT_KEYS = ("challenges", "missions")


def slim_match(payload: dict) -> dict:
    """Pure function: return a copy of the payload without the bulky keys."""
    slim = copy.deepcopy(payload)
    for p in slim.get("info", {}).get("participants", []):
        for key in DROP_PARTICIPANT_KEYS:
            p.pop(key, None)
    return slim
