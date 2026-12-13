import time

from src.riot_client import RiotClient


def test_throttle_waits_when_window_is_full(monkeypatch):
    client = RiotClient("fake-key", limits=[(3, 1.0)])
    slept = []
    fake_now = [100.0]

    monkeypatch.setattr(time, "monotonic", lambda: fake_now[0])

    def fake_sleep(sec):
        slept.append(sec)
        fake_now[0] += sec

    monkeypatch.setattr(time, "sleep", fake_sleep)

    for _ in range(3):
        client._throttle()
    assert slept == []          # first 3 calls go straight through

    client._throttle()          # 4th call must wait for the window to clear
    assert len(slept) == 1 and slept[0] > 0.9


def test_network_timeout_is_retried(monkeypatch):
    import requests

    client = RiotClient("fake-key", limits=[(100, 1.0)])
    monkeypatch.setattr(time, "sleep", lambda s: None)
    calls = {"n": 0}

    class Ok:
        status_code = 200
        headers = {}

        def json(self):
            return {"ok": True}

    def flaky_get(url, params=None, timeout=None):
        calls["n"] += 1
        if calls["n"] < 3:
            raise requests.ReadTimeout("slow")
        return Ok()

    monkeypatch.setattr(client.session, "get", flaky_get)
    assert client._get("https://example.test") == {"ok": True}
    assert calls["n"] == 3
