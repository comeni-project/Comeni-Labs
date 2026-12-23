"""Wiener serves each run phase's words, tone and whether it has ended (audit 4, X7)."""

from wiener_core.state import RunPhase


def test_every_phase_is_served(client):
    phases = client.get("/api/wiener/kinds").json()["phases"]
    assert phases == [{"phase": p.value, "words": p.words, "tone": p.tone.value,
                       "ended": p.ended} for p in RunPhase]


def test_the_browser_tests_read_what_is_served(client):
    """The browser's tests are given this recording (`setupTests.ts`); it is the route's answer,
    so a word changed here cannot leave them testing an old one."""
    import json

    from support.paths import ROOT

    recorded = json.loads((ROOT / "frontend/src/testing/wiener-kinds.json").read_text())
    assert recorded == client.get("/api/wiener/kinds").json()


def test_every_runner_kind_is_served(client):
    from wiener_api.runners import KINDS

    served = client.get("/api/wiener/kinds").json()["runners"]
    assert [r["kind"] for r in served] == list(KINDS)
    assert all(r["label"] for r in served)
    assert next(r for r in served if r["kind"] == "local")["fields"] == []
