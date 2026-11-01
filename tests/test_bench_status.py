"""The bench status bar's server half: slow bench routes stream progress over
SSE, tagged with the bench task that asked (`X-Axb-Task`), so the bench bar
follows only its own work and Compose's generator bar ignores it.

UI half: tests/test_bench_status_ui.py. Contract: docs/MODULES.md, "Bench status bar"."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from axibridge import gencache
from axibridge.events import bus
from axibridge.sources import synthesis as SY
from axibridge.sources._gesture_studies import engine as GE
from axibridge.sources._gesture_studies import studies as ST
from axibridge.sources._synthesis import engine as SE


@pytest.fixture
def client():
    from axibridge.app import create_app
    with TestClient(create_app()) as c:      # the lifespan attaches the event bus
        yield c


@pytest.fixture
def gen_events(monkeypatch):
    """Every `gen` event emitted, recorded on the emitting thread."""
    seen: list[dict] = []
    emit = bus.emit

    def recording(event):
        if event.get("type") == "gen":
            seen.append(dict(event))
        return emit(event)

    monkeypatch.setattr(bus, "emit", recording)
    return seen


def cold() -> None:
    gencache.clear()
    SY.clear_slow_cache()
    SE.clear()
    with GE._SHEETS_LOCK:
        GE._SHEETS.clear()
        GE._MEASURED.clear()


def numeric(events):
    return [e["frac"] for e in events if isinstance(e.get("frac"), (int, float))]


def test_a_synthesis_play_reports_layers_and_inking_tagged_with_its_task(client, gen_events):
    score = client.post("/api/synthesis/start", json={"gallery": "writer:listen", "seed": 4242}).json()["score"]
    cold()
    gen_events.clear()
    r = client.post("/api/generators/preview", json={"module": "synthesis", "params": {"score": score}},
                    headers={"X-Axb-Task": "bt-test-1"})
    assert r.status_code == 200
    assert gen_events and all(e.get("task") == "bt-test-1" for e in gen_events)
    msgs = [e["msg"] for e in gen_events]
    assert any(m.startswith("growing layer ") for m in msgs), msgs
    fracs = numeric(gen_events)
    assert any(0.06 < f < 0.95 for f in fracs), fracs          # real fractions, not just start/end
    play = [e["frac"] for e in gen_events if e["msg"].startswith(("growing layer", "step "))]
    assert play == sorted(play)                                  # a play's bar never goes backwards


def test_slow_synthesis_routes_stream_progress(client, gen_events):
    """The bench's own routes (not just the preview): a writer composing reports
    the layer it grows with no fraction; Keep reports its play."""
    gen_events.clear()
    r = client.post("/api/synthesis/start", json={"gallery": "writer:arch", "seed": 913},
                    headers={"X-Axb-Task": "bt-compose"})
    assert r.status_code == 200
    mine = [e for e in gen_events if e.get("task") == "bt-compose"]
    assert any(e["msg"].startswith("composing with arch") and e["frac"] is None for e in mine), mine

    cold()
    gen_events.clear()
    r = client.post("/api/synthesis/keep", json={"params": {"score": r.json()["score"]}},
                    headers={"X-Axb-Task": "bt-keep"})
    assert r.status_code == 200
    assert [e for e in gen_events if e.get("task") == "bt-keep" and e["msg"].startswith("growing layer")]


def test_a_gesture_study_reports_its_kit_steps(client, gen_events):
    cold()
    gen_events.clear()
    params = {"study": ST.builtin("chorus").model_dump(mode="json"), "values": {}}
    r = client.post("/api/generators/preview", json={"module": "gesture_studies", "params": params},
                    headers={"X-Axb-Task": "bt-gs"})
    assert r.status_code == 200
    steps = [e for e in gen_events if e.get("task") == "bt-gs" and e["msg"].startswith("step ")]
    assert len(steps) >= 3, gen_events
    fracs = [e["frac"] for e in steps]
    assert fracs == sorted(fracs) and 0.05 < fracs[-1] <= 0.95


def test_untagged_or_malformed_task_ids_are_not_echoed(client, gen_events):
    """No header: Compose's own generate/preview progress, untagged as before.
    A value that is not a short plain id is dropped, never reflected."""
    for headers in ({}, {"X-Axb-Task": "<script>"}, {"X-Axb-Task": "x" * 65}):
        cold()
        gen_events.clear()
        params = {"study": ST.builtin("chorus").model_dump(mode="json"), "values": {}}
        r = client.post("/api/generators/preview", json={"module": "gesture_studies", "params": params},
                        headers=headers)
        assert r.status_code == 200
        assert gen_events and not any("task" in e for e in gen_events)
