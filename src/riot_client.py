"""Thin Riot Games API client with rate limiting and retries.

Development keys allow 20 requests / 1 s and 100 requests / 120 s.
The client tracks both windows locally so we rarely hit HTTP 429,
and still obeys the Retry-After header if we do.
"""
from __future__ import annotations

import logging
import time
from collections import deque

import requests

log = logging.getLogger(__name__)

# (max_requests, window_seconds) -- dev/personal key limits
DEFAULT_LIMITS = [(20, 1.0), (100, 120.0)]

# Highest tier first; used for ordering players.
APEX_TIERS = ("challenger", "grandmaster", "master")


class RiotClient:
    def __init__(
        self,
        api_key: str,
        platform: str = "tr1",
        region: str = "europe",
        limits: list[tuple[int, float]] | None = None,
        max_retries: int = 5,
    ) -> None:
        if not api_key:
            raise ValueError("RIOT_API_KEY is empty. Put it in your .env file.")
        self.platform_url = f"https://{platform}.api.riotgames.com"
        self.region_url = f"https://{region}.api.riotgames.com"
        self.limits = limits or DEFAULT_LIMITS
        self.max_retries = max_retries
        self._calls: deque[float] = deque()
        self.session = requests.Session()
        self.session.headers.update({"X-Riot-Token": api_key})

    # ------------------------------------------------------------------ #
    # Low-level helpers
    # ------------------------------------------------------------------ #
    def _throttle(self) -> None:
        """Sleep until sending one more request stays inside every window."""
        longest = max(w for _, w in self.limits)
        while True:
            now = time.monotonic()
            while self._calls and now - self._calls[0] > longest:
                self._calls.popleft()
            wait = 0.0
            for max_req, window in self.limits:
                recent = [t for t in self._calls if now - t < window]
                if len(recent) >= max_req:
                    wait = max(wait, window - (now - recent[0]) + 0.05)
            if wait <= 0:
                self._calls.append(now)
                return
            log.debug("Rate limit window full, sleeping %.2fs", wait)
            time.sleep(wait)

    def _get(self, url: str, params: dict | None = None):
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                resp = self.session.get(url, params=params, timeout=15)
            except (requests.Timeout, requests.ConnectionError) as exc:
                # Slow or dropped connection: back off and try again instead of crashing.
                wait = 2 ** attempt
                log.warning("Network error (%s), retry %d in %ds", type(exc).__name__, attempt, wait)
                time.sleep(wait)
                continue

            if resp.status_code == 200:
                return resp.json()
            if resp.status_code == 404:
                return None
            if resp.status_code == 429:
                wait = float(resp.headers.get("Retry-After", 5))
                log.warning("429 from Riot, sleeping %.0fs", wait)
                time.sleep(wait)
                continue
            if resp.status_code in (500, 502, 503, 504):
                wait = 2 ** attempt
                log.warning("%s from Riot, retry %d in %ds", resp.status_code, attempt, wait)
                time.sleep(wait)
                continue
            if resp.status_code in (401, 403):
                raise PermissionError(
                    "Riot rejected the API key (401/403). Dev keys expire every 24h, "
                    "regenerate it at developer.riotgames.com."
                )
            resp.raise_for_status()
        raise RuntimeError(f"Giving up on {url} after {self.max_retries} attempts")

    # ------------------------------------------------------------------ #
    # Endpoints
    # ------------------------------------------------------------------ #
    def get_league(self, tier: str, queue: str = "RANKED_SOLO_5x5") -> dict:
        """tier: 'challenger', 'grandmaster' or 'master' (apex tiers only)."""
        if tier not in APEX_TIERS:
            raise ValueError(f"Unknown tier {tier!r}, expected one of {APEX_TIERS}")
        url = f"{self.platform_url}/lol/league/v4/{tier}leagues/by-queue/{queue}"
        return self._get(url) or {"entries": []}

    def get_challenger_league(self, queue: str = "RANKED_SOLO_5x5") -> dict:
        return self.get_league("challenger", queue)

    def get_match_ids(self, puuid: str, count: int = 20, queue: int = 420) -> list[str]:
        url = f"{self.region_url}/lol/match/v5/matches/by-puuid/{puuid}/ids"
        return self._get(url, params={"queue": queue, "count": count}) or []

    def get_match(self, match_id: str) -> dict | None:
        url = f"{self.region_url}/lol/match/v5/matches/{match_id}"
        return self._get(url)
