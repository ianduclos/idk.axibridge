"""Step 15d of check.py (document mode): the UI decisions of 2026-11-23 for plotting and the dialogs (branch
native/uiplot, docs/design/2026-11-23-native-ui-ideas.md).

The Plot workspace on the check's own engine, simulator only: it takes over the body (Z7 B), the machine is picked and
connected on it (Z10 B; only the simulator is ever picked), the pass choice runs one pass alone (Z8), every pass goes
with its pen (Z9), the line that matters is large (Z6), Stop moves nothing and Return home brings the carriage back
(Z12 B). A second app on a port with no engine says so and starts one only on a click, which connects nothing (Z11 B).
Then the Pens list (Z1), the Versions tab with undo while it is in front (Z2), the catalogue and the footer's + (Z3),
and the Sheets tab showing the sheet on the canvas (Z5). Kept apart from check.py so branches that each add a step
merge without touching each other's code; `check.py` imports it lazily.
"""

import json
import os
import signal
import subprocess
import time


def texts(state, words):
    return [t for t in state["texts"] if t["text"] == words]


def steady(g, run, words, timeout=30.0):
    """`words` on screen once its place holds still across two readings (the column lays itself out again as a pass
    ends or a log line comes): (inspect, text)."""
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        state = run.settled(lambda s: texts(s, words), f"`{words}` on screen", timeout=max(1.0, deadline - time.monotonic()))
        now = texts(state, words)[-1]
        if last is not None and (now["x"], now["y"]) == (last["x"], last["y"]):
            return state, now
        last = now
        time.sleep(0.2)
    raise g["Failed"](f"`{words}` never held still")


def ws_button(g, run, words, timeout=30.0):
    """A button of the Plot workspace's column (it draws on the body's own layer, not a dialog's)."""
    return g["centre"](steady(g, run, words, timeout)[1])


def plot(run):
    return run.inspect().get("plot")


def wait_plot(g, run, what, probe, timeout=60.0):
    def ready():
        p = plot(run)
        return p if p and probe(p) else None
    return g["wait"](what, ready, timeout, every=0.1)


def machine(run):
    return run.python.get("/api/state")["machine"]


def second_app(g, run, port):
    """Another app on `port`, where no engine answers: same isolated config, its own control port, in the back. Returns
    (process, connection call, its control port)."""
    from ctl import Connection
    control = g["free_port"]()
    token = os.path.join(run.home, "token-second")
    if os.path.exists(token):
        os.remove(token)
    # A config of its own: the check's holds never-saved documents from earlier steps, which a new window offers to
    # restore first (a modal question). Its projects folder is inside it, like the check's.
    config = os.path.join(run.home, "config-second")
    os.makedirs(os.path.join(config, "projects"), exist_ok=True)
    with open(os.path.join(config, "settings.json"), "w", encoding="utf-8") as handle:
        json.dump({"projects_root": os.path.join(config, "projects")}, handle)
    env = dict(os.environ, AXIBRIDGE_CONFIG_DIR=config, AXIBRIDGE_RECOVERY_SECONDS="2")
    for name in ("AXIBRIDGE_CONTROL_PORT", "AXIBRIDGE_CONTROL_TOKEN", "AXIBRIDGE_CONTROL_TOKEN_FILE", "AXIBRIDGE_NO_AUTOCONNECT"):
        env.pop(name, None)
    log = open(os.path.join(run.home, "app-second.log"), "a", encoding="utf-8")
    proc = subprocess.Popen([g["APP"], "--port", str(port), "--control-port", str(control), "--control-token-file", token, "--background"],
                            env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)

    def connect():
        if not os.path.exists(token):
            return None
        with open(token, encoding="utf-8") as handle:
            text = handle.read().strip()
        return Connection(control, text) if text else None

    conn = g["wait"]("the second app's control port", connect, timeout=60, every=0.25)

    def raw(method, params=None):
        return conn.call(method, params or {})

    def call(method, params=None):
        reply = conn.call(method, params or {})
        if not reply.get("ok"):
            raise g["Failed"](f"second app: {method}: {reply.get('error')}")
        return reply.get("result")

    return proc, call, raw, log


def stop_second(g, proc, log, port):
    if proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(5)
    log.close()
    # The engine it started goes with it; one left behind on the temporary port is stopped by its port.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and g["listeners"](port):
        time.sleep(0.2)
    for pid in g["listeners"](port):
        if f"--port {port}" in g["command_line"](pid):
            os.kill(pid, signal.SIGTERM)


def step_uiplot(run, g):
    check, centre, wait, Failed = g["check"], g["centre"], g["wait"], g["Failed"]
    python = run.python
    notes = []
    # Safety first: only the check's own engine, on its temporary port, and only ever the simulator.
    check(run.engine_port != g["USER_PORT"] and run.python_proc is not None and run.python_proc.poll() is None, "not the check's own engine")
    python.request("POST", "/api/backend/select", {"backend": "simulator", "connect": False})
    try:
        python.request("POST", "/api/disconnect", {})
    except Exception:  # noqa: BLE001  (nothing connected: fine)
        pass
    check(machine(run)["backend"] == "simulator" and not machine(run)["connected"], f"the simulator, not connected: {machine(run)}")
    python.request("PUT", "/api/params/simulator", {"time_scale": 1.0})
    run.call("doc.open", {"name": g["PLOT_PROJECT"], "recovery_action": "discard"})
    run.settled(lambda s: s["project"] == g["PLOT_PROJECT"], "the two-pen plot project open", timeout=60)

    # -- Z7 B, Z10 B: the workspace takes over the body; the machine is picked and connected on it ------------------
    run.call("app.command", {"id": "axibridge.plot"})
    p = wait_plot(g, run, "the workspace's estimate", lambda p: p["queue"] == "Ready(0)" and p["plan"] and p["machine"] and p["backends"])
    state = run.inspect()
    check(not any(t["text"] == "Inspector" for t in state["texts"]), "the Inspector is still on screen behind Plot: the workspace does not take over")
    check(any(t["text"].startswith("Plotting: ") for t in state["texts"]), "the stage's label")
    check({b["id"] for b in p["backends"]} >= {"simulator", "native", "pi_ssh"}, f"the backend choice: {p['backends']}")
    labels = {b["id"]: b["label"] for b in p["backends"]}
    check(labels["native"] == "AxiDraw on this Mac" and labels["pi_ssh"] == "AxiDraw through the Pi" and labels["simulator"] == "Simulator", f"labels: {labels}")
    check(not p["machine"]["connected"], "connected before Connect")
    run.settled(lambda s: texts(s, "Connect the machine to start."), "Start waits for Connect")
    run.shot("uiplot-not-connected")
    # The machine select names the simulator; picking it again from the list changes nothing (only ever the simulator).
    g["pick_from_select"](run, steady(g, run, "Simulator")[1], "Simulator")
    run.click(*ws_button(g, run, "Connect"))
    p = wait_plot(g, run, "connected from the workspace", lambda p: (p["machine"] or {}).get("connected") and not p["machine_busy"])
    check(machine(run)["backend"] == "simulator" and (machine(run).get("connect_info") or {}).get("port") == "virtual", f"not the simulator: {machine(run)}")
    check(g["job_idle"](run), "Connect moved the machine")
    run.settled(lambda s: texts(s, "Disconnect") and texts(s, "Start pass 1"), "Disconnect and Start pass 1")
    run.shot("uiplot-connected")
    notes.append("workspace took the body; simulator connected from it")

    # -- Z9: every pass with its pen; Z8: one pass alone through the pass choice ------------------------------------
    passes = p["plan"]["passes"]
    check(len(passes) == 2 and all(x["target"].startswith("pen:") and x["pen_id"] for x in passes), f"passes: {passes}")
    g["pick_from_select"](run, steady(g, run, "All pens in order")[1], f"Only 2 · {g['PEN_B']}")
    p = wait_plot(g, run, "pass 2 alone", lambda p: p["choice"] == 1 and p["order"] == [1] and p["queue"] == "Ready(1)", timeout=15)
    run.click(*ws_button(g, run, "Start pass 2"))
    wait_plot(g, run, "pass 2 running", lambda p: p["queue"] == "Running(1)", timeout=20)
    # Z6: while it runs the line that matters is large.
    p = wait_plot(g, run, "progress with time left", lambda p: p["progress"] and p["progress"].get("remaining") is not None, timeout=20)
    state = run.inspect()
    big = [t for t in state["texts"] if t["text"].endswith(" left")]
    small = texts(state, "Next pen")
    check(big and small and big[0]["h"] > 1.6 * small[0]["h"], f"the time left is not large: {[(t['text'], t['h']) for t in big]} vs {[(t['text'], t['h']) for t in small]}")
    check(p["progress"].get("position") is not None, "no pen position while it runs")
    run.shot("uiplot-running")
    p = wait_plot(g, run, "pass 2 alone done", lambda p: p["queue"] == "Done" and (p["machine"] or {}).get("job_state") == "idle", timeout=120)
    sent = [line for line in p["log"] if line.startswith("Pass ") and "sent" in line]
    check(len(sent) == 1 and sent[0].startswith("Pass 2 sent") and p["finished"] == [False, True], f"only pass 2: {sent}, finished {p['finished']}")
    time.sleep(0.8)
    check(g["job_idle"](run), "a pass started after the chosen one")
    run.shot("uiplot-one-pass-done")
    g["pick_from_select"](run, steady(g, run, f"Only 2 · {g['PEN_B']}")[1], "All pens in order")
    wait_plot(g, run, "all passes again", lambda p: p["choice"] is None and p["order"] == [0, 1] and p["queue"] == "Ready(0)", timeout=15)
    notes.append("pass 2 plotted alone through the choice; every pass by its pen")

    # -- Z12 B: Stop moves nothing; Return home after -----------------------------------------------------------------
    run.click(*ws_button(g, run, "Start pass 1"))
    wait_plot(g, run, "pass 1 running", lambda p: p["queue"] == "Running(0)" and p["progress"] and (p["progress"].get("progress") or 0) > 0.1, timeout=30)
    run.click(*ws_button(g, run, "Stop"))
    p = wait_plot(g, run, "the stop", lambda p: p["queue"].startswith("Halted") and p["homeable"] and (p["machine"] or {}).get("job_state") == "idle", timeout=30)
    held = machine(run)["position"]
    time.sleep(1.0)
    check(machine(run)["position"] == held and g["job_idle"](run), f"the carriage moved after Stop: {held} -> {machine(run)['position']}")
    check(held != [0.0, 0.0], f"stopped at home already: {held}")
    run.settled(lambda s: texts(s, "Return home"), "Return home after the stop")
    run.shot("uiplot-stopped")
    run.click(*ws_button(g, run, "Return home"))
    wait_plot(g, run, "home", lambda p: not p["homeable"] and not p["machine_busy"], timeout=30)
    pos = machine(run)["position"]
    check(abs(pos[0]) < 0.01 and abs(pos[1]) < 0.01 and g["job_idle"](run), f"Return home left the carriage at {pos}")
    run.settled(lambda s: not texts(s, "Return home"), "Return home gone once home")
    notes.append(f"stop left the carriage at {held[0]:.1f}, {held[1]:.1f}; Return home brought it to 0, 0")
    run.click(*ws_button(g, run, "Close"))
    wait("the workspace closed", lambda: plot(run) is None, timeout=10)
    run.settled(lambda s: any(t["text"] == "Inspector" for t in s["texts"]), "the panels back")

    # -- Z11 B: no engine on the port: say so, start on a click, connect nothing ----------------------------------------
    port = g["free_port"]()
    while port in (run.engine_port, run.control_port, g["USER_PORT"]):
        port = g["free_port"]()
    proc, call, raw, log = second_app(g, run, port)
    try:
        g["wait"]("the second window's panels", lambda: any(t["text"] == "Layers" for t in call("ui.inspect")["texts"]), timeout=60, every=0.25)
        # The command is enabled once the window holds its document (a pass or two after its panels show).
        try:
            g["wait"]("File > Plot… enabled in the second window", lambda: (lambda r: r.get("ok"))(raw("app.command", {"id": "axibridge.plot"})), timeout=30, every=0.5)
        except Failed:
            with open(os.path.join(run.shots, "failed-second-app.json"), "w", encoding="utf-8") as handle:
                json.dump(raw("ui.inspect"), handle, indent=1)
            raw("ui.screenshot", {"path": os.path.join(run.shots, "failed-second-app.png")})
            raise
        s2 = g["wait"]("no engine said", lambda: (lambda s: s if (s.get("plot") or {}).get("no_engine") and texts(s, "Start the engine") else None)(call("ui.inspect")), timeout=30)
        check(s2["plot"]["engine"] is None and texts(s2, "No engine is running."), f"the workspace with no engine: {s2['plot']}")
        check(not g["listeners"](port), "an engine was started by opening Plot")
        time.sleep(1.0)
        check(not g["listeners"](port), "an engine started by itself")
        call("ui.screenshot", {"path": os.path.join(run.shots, "uiplot-no-engine.png")})
        b = texts(s2, "Start the engine")[0]
        call("ui.click", {"x": b["x"] + b["w"] / 2, "y": b["y"] + b["h"] / 2})
        s2 = g["wait"]("the engine started on a click", lambda: (lambda s: s if (s.get("plot") or {}).get("engine") and (s["plot"].get("machine") or {}).get("backend") else None)(call("ui.inspect")), timeout=120, every=0.5)
        check(s2["plot"]["started_engine"] and any(f"--port {port}" in g["command_line"](pid) for pid in g["listeners"](port)), f"the started engine: {s2['plot']['engine']}")
        check(s2["plot"]["machine"]["connected"] is False, f"the started engine connected by itself: {s2['plot']['machine']}")
        time.sleep(1.5)
        state2 = call("ui.inspect")
        check(state2["plot"]["machine"]["connected"] is False and texts(state2, "Connect"), "connected without a click")
        call("ui.screenshot", {"path": os.path.join(run.shots, "uiplot-engine-started.png")})
        call("app.quit")
        proc.wait(30)
    finally:
        stop_second(g, proc, log, port)
    check(not g["listeners"](port), "the engine the second app started outlived it")
    notes.append("no engine: said, started on a click, not connected; stopped with its app")

    # -- Z1: the Pens list ----------------------------------------------------------------------------------------------
    run.call("app.command", {"id": "axibridge.pens"})
    state = run.settled(lambda s: s["pens"]["editor"] is not None and g["dialog_texts"](s, "Line mm") and g["dialog_texts"](s, g["PEN_A"]), "the Pens list")
    for heading in ("Name", "Colour", "Line mm", "Opacity", "Barrel mm", "Down %", "Up %"):
        check(g["dialog_texts"](state, heading), f"no `{heading}` column")
    check(not any(run.config in t["text"] or "pens.json" in t["text"] for t in state["texts"]), "the file path is still on the dialog")
    check(not any(t["text"].startswith("Saved through the engine on port") for t in state["texts"]), "the lines about saving are still on top")
    rows = g["dialog_texts"](state, g["PEN_A"]) + g["dialog_texts"](state, g["PEN_B"])
    check(len({round(r["y"]) for r in rows}) == 2, f"one row per pen: {[(r['text'], r['y']) for r in rows]}")
    # The barrel of pen B, typed in its row under its column.
    row_b = g["dialog_texts"](state, g["PEN_B"])[0]
    col = g["dialog_texts"](state, "Barrel mm")[0]
    cell = [t for t in state["texts"] if t["layer"] == "Foreground" and abs(g["centre"](t)[1] - g["centre"](row_b)[1]) < 8 and abs(g["centre"](t)[0] - g["centre"](col)[0]) < 40]
    check(cell, "no barrel cell in pen B's row")
    g["type_into"](run, cell[0], "12")
    pen_b = lambda: next((x for x in run.inspect()["pens"]["pens"] if x["name"] == g["PEN_B"]), {})  # noqa: E731
    wait("pen B's barrel stored", lambda: pen_b().get("barrel_diameter_mm") == 12.0 and run.inspect()["pens"]["writing"] == 0, timeout=20)
    check(next(x for x in python.get("/api/pens") if x["name"] == g["PEN_B"])["barrel_diameter_mm"] == 12.0, "the engine did not get the barrel")
    run.settled(lambda s: True, "the list redrawn")
    run.shot("uiplot-pens-list")
    g["type_into"](run, [t for t in run.inspect()["texts"] if t["layer"] == "Foreground" and abs(g["centre"](t)[1] - g["centre"](row_b)[1]) < 8 and abs(g["centre"](t)[0] - g["centre"](col)[0]) < 40][0], "10")
    wait("pen B's barrel back", lambda: pen_b().get("barrel_diameter_mm") == 10.0 and run.inspect()["pens"]["writing"] == 0, timeout=20)
    run.click(*centre(g["dialog_texts"](run.inspect(), "Close")[0]))
    run.settled(lambda s: s["pens"]["editor"] is None, "the Pens list closed")
    notes.append("pens: one row each, columns, no path; a barrel typed in its row stored through the engine")

    # -- Z2: Versions, a tab; undo works while it is in front -------------------------------------------------------------
    run.call("doc.keep_version", {"name": "uiplot kept"})
    run.call("app.command", {"id": "axibridge.versions"})
    vs = lambda s: s["canvas"]["tool"]["versions"] or {}  # noqa: E731
    state = run.settled(lambda s: vs(s).get("open") and any(t["text"].startswith("Named (") for t in s["texts"]) and texts(s, "uiplot kept"), "the Versions tab in front")
    check(texts(state, "Layers") and texts(state, "Inspector"), "the side panels are not there with the tab")
    run.shot("uiplot-versions-tab")
    layers = run.engine.project()["layers"]
    rev = run.engine.rev()
    run.engine.request("PATCH", f"/api/layers/{layers[0]['id']}", {"name": "renamed under Versions"})
    wait("the edit", lambda: run.engine.rev() == rev + 1, timeout=10)
    run.key("Z", command=True)
    wait("Cmd+Z with the Versions tab in front", lambda: run.engine.layer(layers[0]["id"])["name"] == layers[0]["name"], timeout=10)
    check(vs(run.inspect()).get("open"), "the tab went behind")
    run.click(*centre(texts(run.inspect(), "Layers")[0]))
    run.settled(lambda s: not vs(s).get("open"), "the Layers tab in front again")
    notes.append("versions: a tab; Cmd+Z undid an edit while it was in front")

    # -- Z3: the footer's + makes an empty drawing layer at once; the catalogue opens beside it -------------------------
    before = {l["id"] for l in run.engine.project()["layers"]}
    rev = run.engine.rev()
    run.click(*g["footer_button"](run.inspect(), "new layer"))
    added = wait("the empty layer", lambda: [l for l in run.engine.project()["layers"] if l["id"] not in before], timeout=15)
    check(len(added) == 1 and added[0]["source"].get("generator") == "drawing" and not added[0]["source"]["params"].get("strokes"), f"the + made {added}")
    g["one_step"](run, rev, "the + of the footer")
    run.settled(lambda s: s["selected"] == [added[0]["id"]] and s["canvas"]["tool"]["name"] == "draw", "the new layer selected, Draw taken")
    check(not run.inspect()["library"]["modules"]["open"], "the + opened a dialog")
    run.key("V")
    run.key("Z", command=True)
    wait("the empty layer undone", lambda: added[0]["id"] not in {l["id"] for l in run.engine.project()["layers"]}, timeout=10)
    state = run.settled(lambda s: texts(s, g["CATALOGUE_BUTTON"]), "the catalogue button")
    run.click(*centre(texts(state, g["CATALOGUE_BUTTON"])[0]))
    lib = lambda s: s["library"]["modules"]  # noqa: E731
    state = run.settled(lambda s: lib(s)["open"] and lib(s)["as_new_layer"] and g["dialog_texts"](s, "New Layer"), "the catalogue as New Layer")
    ids = [r["id"] for r in lib(state)["rows"]]
    check(ids[:3] == ["draw:pen", "draw:freehand", "draw:shape"], f"the drawn kinds are not first: {ids[:5]}")
    run.shot("uiplot-catalogue")
    before = {l["id"] for l in run.engine.project()["layers"]}
    rev = run.engine.rev()
    run.call("ui.type", {"text": "polygon / star"})
    run.settled(lambda s: lib(s)["rows"] and lib(s)["rows"][0]["id"] == "polygon", "the catalogue narrowed by typing")
    run.key("Enter")
    added = wait("the layer Enter added", lambda: [l for l in run.engine.project()["layers"] if l["id"] not in before], timeout=20)
    check(len(added) == 1 and added[0]["source"].get("generator") == "polygon", f"Enter added {added}")
    g["one_step"](run, rev, "Enter in the catalogue")
    run.settled(lambda s: not lib(s)["open"], "the catalogue closed after adding")
    run.key("Z", command=True)
    wait("the polygon undone", lambda: added[0]["id"] not in {l["id"] for l in run.engine.project()["layers"]}, timeout=10)
    notes.append("+ made an empty drawing layer (one step, Draw taken); Library… opened New Layer with the drawn kinds first; typed + Enter added")

    # -- Z5: the Sheets tab shows the sheet on the canvas; Plot plots it ------------------------------------------------
    run.call("app.command", {"id": "axibridge.sheets"})
    sheets = lambda: (run.inspect().get("sheets") or {}).get("workspace")  # noqa: E731
    w = wait("the sheet laid out", lambda: (lambda w: w if w and w.get("shown") and w["shown"]["current"] and w["waiting"] is None else None)(sheets()), timeout=90)
    state = run.settled(lambda s: any(t["text"].startswith("Showing: Live sheet") for t in s["texts"]) and texts(s, "Layout") and texts(s, "Tray") and texts(s, "Export"), "the sheet on the canvas, the tab's groups")
    check(texts(state, "Inspector") and texts(state, "Sheets"), "the Sheets tab is not beside Layers with the Inspector")
    run.shot("uiplot-sheets-tab")
    run.click(*centre(texts(state, "Plot…")[-1]))
    p = wait_plot(g, run, "the sheet's estimate", lambda p: p["queue"] == "Ready(0)" and p["plan"], timeout=90)
    check(p["shows"].startswith("Live sheet"), f"Plot from the Sheets tab plots {p['shows']}")
    check(g["job_idle"](run), "opening Plot from Sheets moved the machine")
    run.click(*ws_button(g, run, "Close"))
    wait("the workspace closed", lambda: plot(run) is None, timeout=10)
    run.settled(lambda s: texts(s, "Close") and any(t["text"].startswith("Showing: ") for t in s["texts"]), "back on the Sheets tab")
    run.click(*centre([t for t in run.inspect()["texts"] if t["text"] == "Close"][-1]))
    run.settled(lambda s: not (s.get("sheets") or {}).get("open") and not any(t["text"].startswith("Showing: ") for t in s["texts"]), "Sheets closed, the drawing back")
    # File > Plot with Layers in front plots the drawing again.
    run.call("app.command", {"id": "axibridge.plot"})
    p = wait_plot(g, run, "the drawing's estimate", lambda p: p["queue"] == "Ready(0)" and p["plan"], timeout=60)
    check(p["shows"] == "the drawing", f"Plot with Layers in front plots {p['shows']}")
    run.click(*ws_button(g, run, "Close"))
    wait("the workspace closed", lambda: plot(run) is None, timeout=10)
    notes.append("sheets: a tab, the sheet on the canvas while in front, Plot plotted the sheet; the drawing once closed")
    return "; ".join(notes)
