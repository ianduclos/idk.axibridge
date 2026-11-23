"""`POST /api/backend/select` and the AxiDraw found on USB.

The web app connects it as soon as the native backend is picked; the native app's plot surface sends
``connect: false`` so connecting stays a second, visible step there (native UI decision Z11 B,
docs/design/2026-11-23-native-ui-ideas.md). Hardware-free: the manager's switch and its auto-connect are stubbed.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from axibridge.app import create_app
from axibridge.machine import manager


@pytest.fixture()
def calls(monkeypatch):
    seen: list[str] = []
    monkeypatch.setattr(manager, "select_backend", lambda backend_id: seen.append(f"select {backend_id}"))
    monkeypatch.setattr(manager, "auto_connect", lambda: seen.append("auto_connect") or False)
    return seen


def test_picking_native_connects_a_found_axidraw_by_default(calls):
    with TestClient(create_app()) as client:
        if manager.active.connected:
            pytest.skip("a backend is connected in this process")
        response = client.post("/api/backend/select", json={"backend": "native"})
    assert response.status_code == 200, response.text
    assert calls == ["select native", "auto_connect"]


def test_connect_false_picks_native_without_connecting(calls):
    with TestClient(create_app()) as client:
        response = client.post("/api/backend/select", json={"backend": "native", "connect": False})
    assert response.status_code == 200, response.text
    assert calls == ["select native"]
