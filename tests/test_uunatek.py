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
