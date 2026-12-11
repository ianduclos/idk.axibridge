"""The UUNA TEK 3.0 backend against a fake GRBL port (tests/fake_grbl.py).

Hardware-free by construction: nobody on this project owns the machine yet.
What these pin is the app's side of the wire (what is sent, in which order,
what happens on stop, pause, a refused line, an alarm, a lost acknowledgement,
a dead port) and the machine's place in the manager (its own bed and soft
envelope). What only the real machine can confirm is listed in
docs/UUNATEK.md.
"""

from __future__ import annotations

import threading
import time

import pytest
from fastapi.testclient import TestClient

from axibridge.app import create_app
from axibridge.backends.base import JobControl
from axibridge.backends.grbl_link import GrblError
from axibridge.backends.uunatek import GcodeWriter, UunatekBackend, UunatekParams, thin
from axibridge.machine import SoftLimits, manager
from axibridge.model import Layer, Path, PathDocument
from axibridge.plotting import apply_pen_overrides
from axibridge.stores import Pen, Settings, settings_store

from fake_grbl import FakeGrbl


def doc(*paths: list[tuple[float, float]]) -> PathDocument:
    return PathDocument(layers=[Layer(id=1, name="L", paths=[Path(points=list(p)) for p in paths])],
                        width=300, height=218, source="test")


SQUARE = [(10.0, 10.0), (20.0, 10.0), (20.0, 20.0), (10.0, 20.0), (10.0, 10.0)]


@pytest.fixture()
def rig():
    """A backend connected to a fake port, with short test timings."""
    made: dict = {}

    def build(**fake_kw) -> tuple[UunatekBackend, FakeGrbl]:
        fake = FakeGrbl(**fake_kw)
        backend = UunatekBackend()
        backend.LOST_OK_S = 0.3
        backend.POLL_S = 0.02
        backend.RESET_SETTLE_S = 0.02
        backend.POSITION_EMIT_S = 0.01
        backend._open = lambda port: fake
        backend.connect("fake")
        made["backend"] = backend
        return backend, fake

    yield build
    if "backend" in made:
        made["backend"].deactivate()


def run_plot(backend, document, params=None, control=None):
    events: list[dict] = []
    backend.plot(document, params or UunatekParams(), control or JobControl(), events.append)
    return events


def motion(fake: FakeGrbl, start: int = 0) -> list[str]:
    return [ln for ln in fake.lines[start:] if ln.startswith("G1")]


# -- the G-code writer -------------------------------------------------------


def test_a_path_is_travel_lower_draw_raise():
    w = GcodeWriter(UunatekParams(send_tolerance_mm=0))
    assert w.path([(10, 10), (20, 10), (20, 20.5)]) == [
        "G1 X10 Y10 F8000",
        "G1 Z4 F3000",
        "G1 X20 Y10 F3000",
        "G1 X20 Y20.5",
        "G1 Z1 F3000",
    ]


def test_the_whole_job_never_uses_rapids_and_returns_to_the_origin():
    lines = GcodeWriter(UunatekParams()).document(doc(SQUARE, [(50, 50), (60, 60)]))
    assert lines[:4] == ["G21", "G90", "G94", "G1 Z1 F3000"]
    assert lines[-1] == "G1 X0 Y0 F8000"
    assert not any(ln.startswith("G0") for ln in lines)


def test_pen_delays_become_dwells():
    w = GcodeWriter(UunatekParams(pen_delay_down=250, pen_delay_up=100))
    assert w.pen(True) == ["G1 Z4 F3000", "G4 P0.25"]
    assert w.pen(False) == ["G1 Z1 F3000", "G4 P0.1"]


def test_axis_options_origin_and_work_offset():
    p = UunatekParams(invert_y=True, swap_xy=True)
    w = GcodeWriter(p, origin=(5.0, 7.0), wco=(1.0, 2.0, 0.5))
    # user (10, 20) -> connect (15, 27) -> swapped (27, 15) -> y inverted (27, -15) -> minus WCO
    assert w.user_xy(10, 20) == "X26 Y-17"
    assert w.from_machine(*w.to_machine(15.0, 27.0)) == (15.0, 27.0)
    assert w.pen(True)[0] == "G1 Z3.5 F3000"


def test_coordinates_carry_micrometres_and_no_negative_zero():
    w = GcodeWriter(UunatekParams())
    assert w.xy(1.23456, -0.0001) == "X1.235 Y0"


def test_thinning_drops_only_what_does_not_change_the_line():
    line = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.004), (3.0, 0.0), (3.0, 5.0)]
    assert thin(line, 0.01) == [(0.0, 0.0), (3.0, 0.0), (3.0, 5.0)]
    assert thin(line, 0.0) == line
    closed = thin(SQUARE, 0.01)
    assert closed[0] == closed[-1] and len(closed) == 5


# -- connecting ----------------------------------------------------------------


def test_connect_asks_who_is_there_and_reads_the_travel(rig):
    backend, fake = rig()
    assert backend.connected
    assert "$I" in fake.lines and "$$" in fake.lines
    assert "FluidNC" in backend._firmware
    assert backend.bed(UunatekParams(model="A3")) == (594.0, 420.0)   # the firmware's wins
    assert not motion(fake), "connecting must not move anything"


def test_bed_falls_back_to_the_model_when_settings_cannot_be_read(rig):
    backend, _ = rig(answer_settings=False)
    assert backend.bed(UunatekParams(model="A3")) == (420.0, 297.0)
    assert backend.bed(UunatekParams()) == (594.0, 420.0)


def test_an_alarmed_controller_is_unlocked_on_connect(rig):
    fake = FakeGrbl()
    fake.alarm = True
    backend = UunatekBackend()
    backend.POLL_S, backend.RESET_SETTLE_S = 0.02, 0.02
    backend._open = lambda port: fake
    try:
        backend.connect("fake")
        assert "$X" in fake.lines and not fake.alarm
    finally:
        backend.deactivate()


def test_a_port_that_is_not_grbl_is_refused():
    class Silent:
        def write(self, data): return len(data)
        def readline(self):
            time.sleep(0.01)
            return b""
        def close(self): pass

    backend = UunatekBackend()
    backend._open = lambda port: Silent()
    with pytest.raises(RuntimeError, match="could not reach a G-code controller"):
        backend.connect("fake")
    assert not backend.connected


def test_deactivate_lifts_the_pen_and_releases_the_port(rig):
    backend, fake = rig()
    backend.deactivate()
    assert fake.closed and not backend.connected
    assert fake.lines[-1] == "G1 Z1 F3000"


# -- interactive ------------------------------------------------------------------


def test_pen_jog_goto_and_set_origin(rig):
    backend, fake = rig()
    p = UunatekParams()
    backend.pen(True, p)
    assert fake.lines[-1] == "G1 Z4 F3000"
    assert backend.jog(30, 40, p) == (30.0, 40.0)
    assert fake.lines[-2:] == ["G1 Z1 F3000", "G1 X30 Y40 F8000"]
    backend.set_origin(0, 0)                      # here is the design origin
    assert backend.position() == (0.0, 0.0) and backend.origin_offset() == (30.0, 40.0)
    assert backend.goto(5, 5, p) == (5.0, 5.0)
    assert fake.lines[-1] == "G1 X35 Y45 F8000"
    assert fake.pos[:2] == [35.0, 45.0]


def test_raw_console_sends_a_line_and_returns_the_reply(rig):
    backend, _ = rig()
    reply = backend.raw("$$")
    assert "$130=594.000" in reply and reply.endswith("ok")
    assert backend.raw("?").startswith("<Idle|MPos:")


# -- plotting ----------------------------------------------------------------------


@pytest.mark.parametrize("streaming", ["wait", "buffered"])
def test_a_plot_sends_the_writers_lines_in_order(rig, streaming):
    backend, fake = rig()
    params = UunatekParams(streaming=streaming)
    document = doc(SQUARE, [(50, 50), (60, 60)])
    start = len(fake.lines)
    events = run_plot(backend, document, params)
    assert fake.lines[start:] == GcodeWriter(params).document(document)
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "started" and kinds[-1] == "finished"
    progress = [e for e in events if e["kind"] == "progress"]
    assert [e["paths_done"] for e in progress] == [1, 2] and progress[-1]["progress"] == 1.0
    assert backend.position() == (0.0, 0.0)
    assert fake.pos == [0.0, 0.0, 1.0], "home, pen up"


def test_buffered_streaming_never_overfills_the_receive_buffer(rig):
    backend, fake = rig(line_delay=0.002)
    params = UunatekParams(streaming="buffered", rx_buffer=64, send_tolerance_mm=0)
    zigzag = [(float(i), float(i % 2)) for i in range(120)]
    run_plot(backend, doc(zigzag), params)
    assert 20 < fake.max_pending <= 64


def test_a_plot_at_a_set_origin_is_offset_on_the_machine(rig):
    backend, fake = rig()
    p = UunatekParams()
    backend.jog(100, 50, p)
    backend.set_origin(0, 0)
    start = len(fake.lines)
    run_plot(backend, doc([(1, 1), (2, 2)]), p)
    assert "G1 X101 Y51 F8000" in fake.lines[start:]
    assert fake.lines[-1] == "G1 X100 Y50 F8000"


def test_a_lost_acknowledgement_is_recovered_and_reported(rig):
    backend, fake = rig()
    fake.drop_ok_for = {len(fake.lines) + 6}
    events = run_plot(backend, doc(SQUARE))
    assert events[-1]["kind"] == "finished"
    assert any("went missing" in e.get("message", "") for e in events)
    assert fake.lines[-1] == "G1 X0 Y0 F8000"


def test_a_status_report_glued_to_an_ok_is_still_an_ok(rig):
    backend, fake = rig()
    fake.glue_status = True
    events = run_plot(backend, doc(SQUARE))
    assert events[-1]["kind"] == "finished"
    assert not any("went missing" in e.get("message", "") for e in events)


def test_a_refused_line_fails_the_job_resets_and_leaves_the_pen_up(rig):
    backend, fake = rig()
    fake.error_on = "X20 Y20"
    with pytest.raises(GrblError, match="error:20"):
        run_plot(backend, doc(SQUARE))
    assert fake.resets == 1
    assert backend.connected, "a refused line is not a lost machine"
    assert fake.lines[-1] == "G1 Z1 F3000"
    assert fake.pos[2] == 1.0


def test_an_alarm_fails_the_job_and_is_unlocked(rig):
    backend, fake = rig()
    fake.alarm_on = "X20 Y20"
    with pytest.raises(GrblError, match="alarm"):
        run_plot(backend, doc(SQUARE))
    assert "$X" in fake.lines and not fake.alarm
    assert backend.connected and fake.pos[2] == 1.0


def test_a_dead_port_drops_the_connection(rig):
    backend, fake = rig()
    fake.die_on = "X20 Y20"
    with pytest.raises(GrblError):
        run_plot(backend, doc(SQUARE))
    assert not backend.connected


def _plot_in_thread(backend, document, params, control):
    events: list[dict] = []
    t = threading.Thread(target=lambda: backend.plot(document, params, control, events.append))
    t.start()
    return t, events


def _wait(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


LONG = [[(float(i), 0.0), (float(i), 5.0)] for i in range(200)]


def test_stop_holds_resets_lifts_and_keeps_the_position(rig):
    backend, fake = rig(line_delay=0.003)
    control = JobControl()
    t, events = _plot_in_thread(backend, doc(*LONG), UunatekParams(), control)
    assert _wait(lambda: any(e["kind"] == "progress" for e in events))
    control.stop()
    t.join(timeout=10)
    assert not t.is_alive()
    assert events[-1]["kind"] == "stopped"
    assert b"!" in fake.realtime and fake.resets == 1
    assert fake.lines[-1] == "G1 Z1 F3000"
    assert len(fake.lines) < 400, "the rest of the job was not sent"
    # where the carriage really is, read back from the machine, not assumed home
    assert backend.position() == (fake.pos[0], fake.pos[1]) != (0.0, 0.0)


def test_pause_waits_with_the_pen_up_and_resume_continues(rig):
    backend, fake = rig(line_delay=0.003)
    control = JobControl()
    t, events = _plot_in_thread(backend, doc(*LONG[:40]), UunatekParams(), control)
    assert _wait(lambda: any(e["kind"] == "progress" for e in events))
    control.pause()
    assert _wait(lambda: fake.lines[-1].startswith("G1 Z1"))
    time.sleep(0.1)
    frozen = len(fake.lines)
    time.sleep(0.1)
    assert len(fake.lines) == frozen and fake.lines[-1] == "G1 Z1 F3000"
    assert b"!" not in fake.realtime
    control.resume()
    t.join(timeout=10)
    assert events[-1]["kind"] == "finished"


def test_immediate_pause_is_a_feed_hold_and_resume_releases_it(rig):
    backend, fake = rig(line_delay=0.003)
    control = JobControl()
    params = UunatekParams(pause_mode="immediate")
    t, events = _plot_in_thread(backend, doc(*LONG[:40]), params, control)
    assert _wait(lambda: any(e["kind"] == "progress" for e in events))
    control.pause()
    assert _wait(lambda: fake.hold)
    control.resume()
    t.join(timeout=10)
    assert fake.realtime.count(b"~") == 1 and not fake.hold
    assert events[-1]["kind"] == "finished"


def test_position_events_come_from_the_machine(rig):
    backend, fake = rig(line_delay=0.002)
    zigzag = [(float(i), float(i % 2) * 3) for i in range(150)]
    events = run_plot(backend, doc(zigzag), UunatekParams(send_tolerance_mm=0))
    positions = [e for e in events if e["kind"] == "position"]
    assert positions and any(e["position"] != [0.0, 0.0] for e in positions)
    assert any(e["pen_down"] for e in positions)


# -- estimate -------------------------------------------------------------------------


def test_the_estimate_uses_feeds_and_the_firmwares_acceleration(rig):
    backend, _ = rig()
    p = UunatekParams(feed_draw=3000)
    job = backend.estimate(doc([(0, 0), (500, 0)]), p)
    # 500 mm at 50 mm/s under 800 mm/s² ($121, the slower axis): 10 s plus the ramps
    assert 10.0 < job.pen_down_duration < 10.2
    assert job.pen_lifts == 1 and job.pen_lift_duration > 0
    corners = backend.estimate(doc([(float(i), float(i % 2) * 5) for i in range(100)]), p)
    straight = backend.estimate(doc([(0, 0), (corners.pen_down_distance, 0)]), p)
    assert corners.pen_down_duration > straight.pen_down_duration * 1.5, "corners cost time"


def test_a_pens_millimetre_heights_override_the_params():
    pen = Pen(name="marker", pen_pos_down=30, pen_z_down=5.5, pen_z_up=0.5)
    p = apply_pen_overrides(UunatekParams(), pen)
    assert (p.pen_z_down, p.pen_z_up) == (5.5, 0.5)
    assert apply_pen_overrides(UunatekParams(), Pen(name="plain")) == UunatekParams()


# -- the machine's place in the manager -------------------------------------------------


@pytest.fixture()
def machine():
    """Restore the manager's process-wide state after a test switches machine."""
    before = (manager.active_id, manager._shared_limits, dict(manager._own_limits))
    # a known start, whatever earlier tests left in this process-wide object
    manager.active_id, manager._shared_limits, manager._own_limits = "simulator", SoftLimits(), {}
    settings_store.update({"soft_limits_by_backend": {}, "backend_params": {}})
    yield manager
    manager.active.deactivate()
    manager.active_id, manager._shared_limits = before[0], before[1]
    manager._own_limits = before[2]
    settings_store.update({"soft_limits_by_backend": {}, "backend_params": {}})


def test_the_default_machine_is_still_the_axidraw(machine):
    assert machine.active_id == "simulator"
    assert machine.machine_bed() == (300.0, 218.0)
    assert (machine.limits.width, machine.limits.height) == (300, 218)
    assert machine.status()["bed"] == {"width": 300.0, "height": 218.0}


def test_the_uunatek_has_its_own_bed_and_envelope(machine):
    machine.limits = SoftLimits(width=250, height=200)       # a hand-tuned AxiDraw envelope
    machine.active_id = "uunatek"  # not select_backend: its event needs a live loop
    assert machine.machine_bed() == (594.0, 420.0)
    assert (machine.limits.width, machine.limits.height) == (594.0, 420.0)
    machine.limits = SoftLimits(width=500, height=400)
    machine.persist_limits()
    assert settings_store.settings.soft_limits_by_backend["uunatek"]["width"] == 500
    machine.active_id = "simulator"  # not select_backend: its event needs a live loop
    assert (machine.limits.width, machine.limits.height) == (250, 200), "never carried across"


def test_the_model_sets_the_uunatek_envelope_until_it_is_hand_tuned(machine):
    from axibridge.session import session
    machine.active_id = "uunatek"  # not select_backend: its event needs a live loop
    session.set_params("uunatek", {"model": "A3"})
    assert machine.machine_bed() == (420.0, 297.0)
    assert (machine.limits.width, machine.limits.height) == (420.0, 297.0)
    machine.limits = SoftLimits(width=400, height=280)
    session.set_params("uunatek", {"model": "A2"})
    assert (machine.limits.width, machine.limits.height) == (400, 280)


def test_the_simulator_can_stand_in_for_the_uunatek(machine):
    from axibridge.session import session
    session.set_params("simulator", {"machine": "uunatek"})
    assert machine.machine_bed() == (594.0, 420.0)
    assert (machine.limits.width, machine.limits.height) == (594.0, 420.0)
    big = doc([(10, 10), (580, 410)])
    assert machine.bed_problems(big, *machine.machine_bed()) == []
    assert machine.check_envelope(big) == []
    session.set_params("simulator", {"machine": "axidraw"})
    assert machine.bed_problems(big, *machine.machine_bed())
    assert machine.check_envelope(big)


def test_state_lists_the_backend_and_the_machine_bed(machine):
    with TestClient(create_app()) as client:
        state = client.get("/api/state").json()
    ids = {b["id"]: b for b in state["backends"]}
    assert ids["uunatek"]["available"] and ids["uunatek"]["capabilities"]["requires_serial_port"]
    assert "feed_draw" in ids["uunatek"]["params_schema"]["properties"]
    assert state["machine"]["bed"] == {"width": 300.0, "height": 218.0}
    assert state["bed"] == {"width": 300.0, "height": 218.0}


def test_a3_and_a2_paper_presets_are_offered_once():
    old = Settings(paper_presets=[{"name": "A4", "width": 210, "height": 297}])
    assert [p.name for p in old.paper_presets] == ["A4", "A3", "A2"]
    kept = Settings(**{**old.model_dump(), "paper_presets": [{"name": "A4", "width": 210, "height": 297}]})
    assert [p.name for p in kept.paper_presets] == ["A4"], "a deleted preset stays deleted"


# -- per-layer pen-down heights (the ladder's hook) ------------------------------------


def test_a_job_can_lower_each_layers_paths_to_its_own_height():
    two = PathDocument(layers=[Layer(id=1, paths=[Path(points=[(0, 0), (0, 5)])]),
                               Layer(id=2, paths=[Path(points=[(5, 0), (5, 5)])])])
    p = UunatekParams(layer_pen_z_down={2: 6.5})
    downs = [ln for ln in GcodeWriter(p).document(two) if ln.startswith("G1 Z") and not ln.startswith("G1 Z1 ")]
    assert downs == ["G1 Z4 F3000", "G1 Z6.5 F3000"], "layer 1 the params' height, layer 2 its own"


def test_the_per_layer_heights_are_never_stored_or_shown_and_are_bounded():
    p = UunatekParams(layer_pen_z_down={1: 3.0})
    assert "layer_pen_z_down" not in p.model_dump()
    assert "layer_pen_z_down" not in UunatekParams.model_json_schema()["properties"]
    with pytest.raises(ValueError):
        UunatekParams(layer_pen_z_down={1: 13.0})


# -- mechanical home ---------------------------------------------------------------------


def test_mechanical_home_is_off_by_default_and_refuses(rig):
    backend, fake = rig()
    assert UunatekParams().home_command == "off"
    start = len(fake.lines)
    with pytest.raises(RuntimeError, match="Mechanical home is off"):
        backend.mechanical_home(UunatekParams())
    assert fake.lines[start:] == [], "nothing sent"


def test_mechanical_home_refuses_when_not_connected():
    with pytest.raises(RuntimeError, match="not connected"):
        UunatekBackend().mechanical_home(UunatekParams(home_command="$H"))


def test_mechanical_home_lifts_homes_rereads_and_clears_the_origin(rig):
    backend, fake = rig()
    p = UunatekParams(home_command="$H")
    backend.jog(30, 40, p)
    backend.set_origin(0, 0)
    backend.pen(True, p)
    fake.home_pos = (0.5, 0.25, 0.0)       # where this firmware says the homed carriage is
    start = len(fake.lines)
    info = backend.mechanical_home(p)
    assert fake.lines[start:] == ["G1 Z1 F3000", "$H"], "the pen lifts before anything moves"
    assert info == {"command": "$H", "position": [0.5, 0.25], "origin_cleared": True}
    assert backend.origin_offset() == (0.0, 0.0)
    assert backend.position() == (0.5, 0.25), "read back from the machine, not assumed"


def test_g28_home_is_the_makers_command(rig):
    backend, fake = rig()
    p = UunatekParams(home_command="G28")
    backend.jog(10, 10, p)
    info = backend.mechanical_home(p)
    assert fake.lines[-1] == "G90 G28" and info["command"] == "G90 G28"
    assert backend.position() == (0.0, 0.0) and info["origin_cleared"] is False


def test_a_firmware_without_homing_refuses_and_nothing_changes(rig):
    backend, fake = rig()
    fake.homing = "error"
    p = UunatekParams(home_command="$H")
    backend.jog(30, 40, p)
    backend.set_origin(0, 0)
    with pytest.raises(RuntimeError, match=r"refused \$H .*error:5.*set Mechanical home back to off"):
        backend.mechanical_home(p)
    assert backend.connected and fake.resets == 0
    assert backend.origin_offset() == (30.0, 40.0), "a refused command keeps the origin"
    assert backend.position() == (0.0, 0.0)


def test_a_failed_homing_cycle_resets_unlocks_and_lifts(rig):
    backend, fake = rig()
    fake.homing = "alarm"
    with pytest.raises(RuntimeError, match="homing failed.*reset and unlocked"):
        backend.mechanical_home(UunatekParams(home_command="$H"))
    assert backend.connected and not fake.alarm and "$X" in fake.lines
    assert fake.resets == 1 and fake.lines[-1] == "G1 Z1 F3000"


# -- the probe auto-connect uses ---------------------------------------------------------


class _Silent:
    def write(self, data): return len(data)
    def readline(self):
        time.sleep(0.01)
        return b""
    def close(self): pass


def test_the_probe_asks_for_status_and_sends_no_gcode():
    fake = FakeGrbl()
    backend = UunatekBackend()
    backend._open = lambda port: fake
    assert backend.probe("fake")
    assert b"?" in fake.realtime and fake.closed
    assert not [ln for ln in fake.lines if ln], "no G-code line, no $ command"
    backend.PROBE_TIMEOUT_S = 0.2
    backend._open = lambda port: _Silent()
    assert not backend.probe("other")


# -- through the manager and the API (the fake port behind the real singletons) ---------


def _wait_idle(timeout=10.0):
    assert _wait(lambda: manager.job_state == "idle", timeout), "the job never finished"


@pytest.fixture()
def live_uunatek(machine, bus_messages, monkeypatch):
    """The manager's own UUNA TEK backend, selected and connected to a fake
    port; the session's uunatek params back to defaults afterwards."""
    from axibridge.session import session

    uu = manager.backends["uunatek"]
    fake = FakeGrbl()
    for name, value in (("LOST_OK_S", 0.3), ("POLL_S", 0.02), ("RESET_SETTLE_S", 0.02),
                        ("POSITION_EMIT_S", 0.01), ("_open", lambda port: fake)):
        monkeypatch.setattr(uu, name, value)
    manager.active_id = "uunatek"  # not select_backend: its event needs a live loop
    manager.connect("fake")
    yield uu, fake
    uu.deactivate()  # also when a test switched the manager away from it
    session.set_params("uunatek", {})


@pytest.fixture()
def bus_messages(monkeypatch):
    from axibridge.events import bus
    seen: list[dict] = []
    monkeypatch.setattr(bus, "emit", seen.append)  # also: no live event loop needed
    return seen


def _messages(events):
    return [e["message"] for e in events if e.get("kind") == "message"]


def test_mechanical_home_through_the_manager_and_the_api(live_uunatek, bus_messages):
    from axibridge.session import session
    uu, fake = live_uunatek
    with TestClient(create_app()) as client:
        r = client.post("/api/machine/mechanical_home")
        assert r.status_code == 409 and "Mechanical home is off" in r.json()["detail"]
        session.set_params("uunatek", {"home_command": "$H"})
        r = client.post("/api/machine/mechanical_home")
        assert r.status_code == 200, r.text
        assert r.json()["home"]["command"] == "$H" and "$H" in fake.lines
    assert any(m.startswith("mechanical home ($H) done") for m in _messages(bus_messages))


def test_mechanical_home_refuses_while_a_job_runs(live_uunatek):
    uu, fake = live_uunatek
    manager._job_state = "plotting"
    try:
        with pytest.raises(RuntimeError, match="busy plotting"):
            manager.mechanical_home(UunatekParams(home_command="$H"))
    finally:
        manager._job_state = "idle"
    assert "$H" not in fake.lines


def test_a_backend_without_homing_refuses(machine, bus_messages):
    manager.connect(None)  # the simulator
    with pytest.raises(RuntimeError, match="no mechanical home"):
        manager.mechanical_home(manager.active.Params())


def test_the_existing_test_stroke_runs_on_the_uunatek(live_uunatek):
    uu, fake = live_uunatek
    start = len(fake.lines)
    with TestClient(create_app()) as client:
        r = client.post("/api/calibration/teststroke", json={})
        assert r.status_code == 200, r.text
        _wait_idle()
        sent = fake.lines[start:]  # inside: the app's shutdown disconnects (pen up)
    assert sent[:4] == ["G21", "G90", "G94", "G1 Z1 F3000"]
    assert "G1 X20 Y20 F8000" in sent and "G1 Z4 F3000" in sent and "G1 X40 Y20 F3000" in sent
    assert sent[-1] == "G1 X0 Y0 F8000"


# -- the pen-height ladder ----------------------------------------------------------------


def test_ladder_heights_step_down_and_stay_in_the_pens_travel():
    from axibridge import calibration
    assert calibration.z_heights(2.0, 0.5, 4) == [2.0, 2.5, 3.0, 3.5]
    assert calibration.z_heights(2.0, 0.1, 4) == [2.0, 2.1, 2.2, 2.3], "no float noise"
    assert calibration.z_heights(9.0, 1.0, 4) == [9.0, 10.0, 11.0, 12.0]
    with pytest.raises(ValueError):
        calibration.z_heights(10.0, 1.0, 4)   # would reach 13 mm: refused, never clamped
    with pytest.raises(ValueError):
        calibration.z_heights(2.0, 0.0, 4)
    with pytest.raises(ValueError):
        calibration.z_heights(2.0, 0.5, 21)
    assert (calibration.Z_MIN_MM, calibration.Z_MAX_MM) == (
        UunatekParams.model_fields["pen_z_down"].metadata[0].ge,
        UunatekParams.model_fields["pen_z_down"].metadata[1].le)


def test_ladder_geometry_is_parallel_strokes_left_to_right():
    from axibridge import calibration
    d = calibration.z_ladder([2.0, 2.5, 3.0], x=20, y=20, length=15, spacing=5)
    assert [layer.id for layer in d.layers] == [1, 2, 3]
    assert [layer.paths[0].points for layer in d.layers] == [
        [(20, 20), (20, 35)], [(25, 20), (25, 35)], [(30, 20), (30, 35)]]


def test_the_ladder_plots_each_stroke_lower_in_one_job(live_uunatek, bus_messages):
    uu, fake = live_uunatek
    start = len(fake.lines)
    with TestClient(create_app()) as client:
        r = client.post("/api/calibration/zladder", json={"z_start": 2, "z_step": 0.5, "count": 4})
        assert r.status_code == 200, r.text
        assert r.json()["heights"] == [2.0, 2.5, 3.0, 3.5]
        _wait_idle()
        sent = fake.lines[start:]
    downs = [ln for ln in sent if ln.startswith("G1 Z") and not ln.startswith("G1 Z1 ")]
    assert downs == ["G1 Z2 F3000", "G1 Z2.5 F3000", "G1 Z3 F3000", "G1 Z3.5 F3000"]
    xs = [ln for ln in sent if ln.endswith("F8000")]
    assert xs[:4] == ["G1 X20 Y20 F8000", "G1 X25 Y20 F8000", "G1 X30 Y20 F8000", "G1 X35 Y20 F8000"]
    assert "pen-height ladder, left to right: 2, 2.5, 3, 3.5 mm" in _messages(bus_messages)


def test_the_ladder_is_a_normal_job_stop_applies(live_uunatek):
    uu, fake = live_uunatek
    fake.line_delay = 0.01
    with TestClient(create_app()) as client:
        r = client.post("/api/calibration/zladder", json={"count": 20, "z_step": 0.1})
        assert r.status_code == 200, r.text
        assert manager.job_state == "plotting"
        client.post("/api/plot/stop", json={})
        _wait_idle()
        assert fake.resets == 1 and fake.lines[-1] == "G1 Z1 F3000"
        assert len([ln for ln in fake.lines if ln.startswith("G1 Z") and ln != "G1 Z1 F3000"]) < 20


def test_the_ladder_refuses_off_the_bed_and_off_the_uunatek(live_uunatek, machine):
    with TestClient(create_app()) as client:
        r = client.post("/api/calibration/zladder", json={"x": 590, "count": 5})
        assert r.status_code == 409 and "outside the bed" in r.json()["detail"]
        r = client.post("/api/calibration/zladder", json={"z_step": 0})
        assert r.status_code == 422
        manager.active_id = "simulator"  # an AxiDraw, pen heights in percent
        r = client.post("/api/calibration/zladder", json={})
        assert r.status_code == 409 and "for the UUNA TEK" in r.json()["detail"]


def test_the_simulator_standing_in_can_rehearse_the_ladder(machine, bus_messages):
    from axibridge.session import session
    session.set_params("simulator", {"machine": "uunatek", "time_scale": 1000})
    try:
        manager.connect(None)
        with TestClient(create_app()) as client:
            r = client.post("/api/calibration/zladder", json={"count": 3})
            assert r.status_code == 200, r.text
            assert r.json()["heights"] == [2.0, 2.5, 3.0]
            _wait_idle()
    finally:
        session.set_params("simulator", {})


# -- auto-connect -------------------------------------------------------------------------


@pytest.fixture()
def ports(machine, bus_messages, monkeypatch):
    """Port discovery and the serial ports themselves, faked: ``grbl`` names
    the CH340 ports where a GRBL controller answers; the rest stay silent."""
    import axibridge.machine as machine_mod
    from axibridge.backends import uunatek as uunatek_mod

    uu = manager.backends["uunatek"]
    state = {"ebb": None, "ch340": [], "grbl": set(), "opened": []}
    for name, value in (("LOST_OK_S", 0.3), ("POLL_S", 0.02), ("PROBE_TIMEOUT_S", 0.2)):
        monkeypatch.setattr(uu, name, value)

    def open_port(port):
        state["opened"].append(port)
        return FakeGrbl() if port in state["grbl"] else _Silent()

    monkeypatch.setattr(uu, "_open", open_port)
    monkeypatch.setattr(machine_mod, "find_ebb_port", lambda: state["ebb"])
    monkeypatch.setattr(uunatek_mod, "find_ch340_ports", lambda: list(state["ch340"]))
    return state


def test_auto_connect_picks_the_one_ch340_that_answers_as_grbl(ports, bus_messages):
    ports["ch340"] = ["/dev/cu.wchusbserial1", "/dev/cu.wchusbserial2"]
    ports["grbl"] = {"/dev/cu.wchusbserial2"}
    assert manager.auto_connect()
    assert manager.active_id == "uunatek" and manager.active.connected
    assert manager.status()["connect_info"]["port"] == "/dev/cu.wchusbserial2"
    assert "auto-connected to the UUNA TEK on /dev/cu.wchusbserial2" in _messages(bus_messages)


def test_auto_connect_does_nothing_with_two_grbl_controllers_and_says_why(ports, bus_messages):
    ports["ch340"] = ["/dev/a", "/dev/b"]
    ports["grbl"] = {"/dev/a", "/dev/b"}
    assert not manager.auto_connect()
    assert manager.active_id == "simulator" and not manager.active.connected
    assert any("2 G-code controllers answered" in m for m in _messages(bus_messages))


def test_auto_connect_does_nothing_without_an_answer(ports, bus_messages):
    assert not manager.auto_connect() and ports["opened"] == []       # no candidate at all
    ports["ch340"] = ["/dev/arduino"]
    assert not manager.auto_connect(), "a CH340 that is not GRBL"
    assert manager.active_id == "simulator" and _messages(bus_messages) == []


def test_the_axidraw_still_comes_first(ports, monkeypatch):
    ports["ebb"] = "/dev/cu.usbmodem1"
    ports["ch340"], ports["grbl"] = ["/dev/a"], {"/dev/a"}
    native = manager.backends["native"]
    monkeypatch.setattr(native, "available", lambda: (False, "no pyaxidraw in this test"))
    assert not manager.auto_connect()
    assert ports["opened"] == [], "an EBB port found: the CH340 is never looked at"
    assert manager.active_id == "simulator"


def test_never_while_connected_or_plotting(ports):
    ports["ch340"], ports["grbl"] = ["/dev/a"], {"/dev/a"}
    manager._job_state = "plotting"
    try:
        assert not manager.auto_connect()
    finally:
        manager._job_state = "idle"
    manager.connect(None)  # the simulator
    assert not manager.auto_connect()
    assert ports["opened"] == [] and manager.active_id == "simulator"


def test_after_a_manual_pick_only_that_machine(ports):
    ports["ebb"] = "/dev/cu.usbmodem1"
    ports["ch340"], ports["grbl"] = ["/dev/a"], {"/dev/a"}
    manager.active_id = "uunatek"  # picked by hand (not select_backend: its event needs a live loop)
    assert manager.auto_connect(only="uunatek")
    assert ports["opened"] == ["/dev/a"], "one candidate, already the backend: connect confirms, no probe"
    manager.active.disconnect()
    manager.active_id = "native"
    ports["opened"].clear()
    manager.backends["native"].available = lambda: (False, "test")
    try:
        assert not manager.auto_connect(only="native")
    finally:
        del manager.backends["native"].available
    assert ports["opened"] == [] and manager.active_id == "native", "never a switch to the UUNA TEK"

