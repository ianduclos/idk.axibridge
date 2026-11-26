"""Step 15e of check.py (document mode): the document's own bed and the plot optimisation (branch native/docbed).

In the Plot workspace's Document section: the bed select picks UUNA TEK A2 (594 x 420), one undo step, nothing moves;
the canvas, the document's resolved bed and the plan follow it; the column says the simulator (an AxiDraw's bed) is
smaller. A Draw stroke into the A2 corner keeps its points past 300 x 218. The Optimisation section's Sort across
layers and Crop to change the document's plot options, one undo step each, estimated again. Cmd+Z undoes them; the
bed goes back to the AxiDraw's through the select and through undo. Kept apart from check.py like check_uiplot.py.
"""

import math
import time

A2 = "UUNA TEK A2 · 594 × 420"
AXIDRAW = "AxiDraw V3 · 300 × 218"


def texts(state, words):
    return [t for t in state["texts"] if t["text"] == words]


def doc_state(run):
    return run.call("doc.state")


def bed_of(run):
    return doc_state(run)["project"]["bed"]


def options_of(run):
    return doc_state(run)["project"]["plot_options"]


def rev_of(run):
    return doc_state(run)["rev"]


def plot(run):
    return run.inspect().get("plot")


def show_in_column(g, run, words, timeout=30.0):
    """Scrolls the workspace's column until `words` is painted, and returns that text once it holds still."""
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        state = run.inspect()
        found = texts(state, words)
        if found:
            now = found[-1]
            if last is not None and (now["x"], now["y"]) == (last["x"], last["y"]):
                return state, now
            last = now
            time.sleep(0.2)
            continue
        # the column is the window's last 360 points or so: turn the wheel there
        w = state["window"]
        width = w.get("width") or w.get("w") or 1440
        height = w.get("height") or w.get("h") or 900
        run.call("ui.wheel", {"x": width - 150, "y": height * 0.6, "dx": 0, "dy": -240})
        time.sleep(0.15)
    raise g["Failed"](f"`{words}` never showed in the Plot column")


def wait_rev(g, run, rev, what, timeout=30.0):
    g["wait"](what, lambda: rev_of(run) > rev, timeout)
    run.settled(lambda s: s["pending"] == 0, f"{what}: the app settled")


def step_docbed(run, g):
    check, wait, Failed = g["check"], g["wait"], g["Failed"]
    notes = []
    run.call("doc.open", {"name": g["PLOT_PROJECT"], "recovery_action": "discard"})
    run.settled(lambda s: s["project"] == g["PLOT_PROJECT"], "the plot project open", timeout=60)
    run.python.request("POST", "/api/backend/select", {"backend": "simulator", "connect": False})
    check(bed_of(run) == {"width": 300.0, "height": 218.0}, f"a document's bed starts as the AxiDraw's: {bed_of(run)}")
    transforms = [l["transform"] for l in doc_state(run)["project"]["layers"]]

    # -- the bed: A2 from the select, one undo step, nothing moves -------------------------------------------------------
    run.call("app.command", {"id": "axibridge.plot"})
    wait("the workspace's estimate", lambda: (lambda p: p and p["plan"] and p["machine"])(plot(run)), timeout=60)
    show_in_column(g, run, "Optimisation")
    show_in_column(g, run, "Bed width (mm)")
    _, face = show_in_column(g, run, AXIDRAW)
    run.shot("docbed-document-section")
    rev = rev_of(run)
    g["pick_from_select"](run, face, A2)
    wait_rev(g, run, rev, "the bed set")
    check(rev_of(run) == rev + 1, f"the bed took {rev_of(run) - rev} steps, not one")
    check(bed_of(run) == {"width": 594.0, "height": 420.0}, f"bed: {bed_of(run)}")
    check([l["transform"] for l in doc_state(run)["project"]["layers"]] == transforms, "a layer moved with the bed")
    wait("the canvas on the A2 bed", lambda: (run.call("doc.resolved").get("bed") or {}).get("width") == 594.0, timeout=30)
    wait("estimated again on the A2 bed", lambda: (lambda p: p and p["plan"] and p["plan"]["rev"] == rev_of(run))(plot(run)), timeout=60)
    state, _ = show_in_column(g, run, A2)
    warned = [t for t in state["texts"] if t["text"].startswith("This machine's bed is 300 × 218 mm")]
    check(warned, "no word that the simulator's (AxiDraw) bed is smaller than the A2 document")
    run.shot("docbed-a2")
    notes.append("A2 from the select: one step, layers unmoved, canvas and plan on 594 x 420, the smaller machine said")

    # -- the optimisation: Sort across layers and Crop to, one step each, then undo -----------------------------------------
    before = options_of(run)
    check(before.get("two_opt") is True and before.get("sort_across_layers") is False, f"PlotOptions defaults: {before}")
    _, box = show_in_column(g, run, "Sort across layers")
    rev = rev_of(run)
    run.click(*g["centre"](box))
    wait_rev(g, run, rev, "Sort across layers on")
    after = options_of(run)
    check(after["sort_across_layers"] is True and rev_of(run) == rev + 1, f"sort_across_layers: {after}, {rev_of(run) - rev} steps")
    check({k: v for k, v in after.items() if k != "sort_across_layers"} == {k: v for k, v in before.items() if k != "sort_across_layers"}, "other options changed with it")
    _, face = show_in_column(g, run, "No crop")
    rev = rev_of(run)
    g["pick_from_select"](run, face, "Whole bed")
    wait_rev(g, run, rev, "crop to the bed")
    check(options_of(run)["crop"] == "bed", f"crop: {options_of(run)['crop']}")
    show_in_column(g, run, "Crop margin (mm)")
    wait("estimated again with the crop", lambda: (lambda p: p and p["plan"] and p["plan"]["rev"] == rev_of(run))(plot(run)), timeout=60)
    run.shot("docbed-optimisation")
    rev = rev_of(run)
    run.call("app.command", {"id": "edit.undo"})
    wait("the crop undone", lambda: options_of(run)["crop"] == "off", timeout=15)
    run.call("app.command", {"id": "edit.undo"})
    wait("sort across layers undone", lambda: options_of(run)["sort_across_layers"] is False, timeout=15)
    check(bed_of(run)["width"] == 594.0, "undoing the options undid the bed")
    notes.append("Sort across layers and Crop to: one step each, estimated again, undone")
    run.click(*g["centre"](show_in_column(g, run, "Close")[1]))
    wait("the workspace closed", lambda: plot(run) is None, timeout=10)

    # -- a Draw stroke into the A2 corner keeps its points past 300 x 218 ------------------------------------------------------
    # Fit the view to the A2 paper: a double click on empty paper (canvas.rs), at a point of the bed off the drawing.
    pts = [p for l in run.call("doc.resolved", {"points": True})["layers"] for path in l.get("paths", []) for p in path["points"]]
    xs, ys = [p[0] for p in pts] or [0.0], [p[1] for p in pts] or [0.0]
    state = run.inspect()
    x0, y0, x1, y1 = state["canvas"]["view"]["rect"]
    empty = None
    for mx in range(20, 590, 10):
        for my in range(20, 416, 10):
            if min(xs) - 15 < mx < max(xs) + 15 and min(ys) - 15 < my < max(ys) + 15:
                continue
            sx, sy = g["to_screen"](state, mx, my)
            if x0 + 30 < sx < x1 - 30 and y0 + 30 < sy < y1 - 30:
                empty = (sx, sy)
                break
        if empty:
            break
    check(empty is not None, "no empty paper on screen to double click")
    run.call("ui.click", {"x": empty[0], "y": empty[1], "count": 2})
    run.settled(lambda s: True, "the view fitted")
    time.sleep(0.5)
    state = run.inspect()
    run.key("N")
    state = run.settled(lambda s: s["canvas"]["tool"]["name"] == "draw", "N takes Draw")
    start = g["screen_in_view"](state, (450.0, 330.0))
    end = g["screen_in_view"](state, (585.0, 412.0))
    rev = rev_of(run)
    # A drawing layer selected takes the stroke; with none, a new drawing layer does (pen.rs `store_stroke`).
    layers_before = doc_state(run)["project"]["layers"]
    counts = {l["id"]: len(l["source"]["params"].get("strokes") or []) for l in layers_before if l["source"].get("generator") == "drawing"}
    run.call("ui.click", {"x": start[0], "y": start[1], "hold": True})
    for i in range(1, 25):
        t = i / 24
        run.call("ui.move", {"x": start[0] + (end[0] - start[0]) * t, "y": start[1] + (end[1] - start[1]) * t + 12 * math.sin(t * math.pi)})
    run.call("ui.release", {"x": end[0], "y": end[1]})
    wait_rev(g, run, rev, "the stroke stored")
    log = run.call("doc.log")
    stroke_steps = f"{rev_of(run) - rev}: {[(e.get('op') or e) if isinstance(e, dict) else e for e in log[-3:]]}"[:1500]
    drawings = [l for l in doc_state(run)["project"]["layers"] if l["source"].get("generator") == "drawing"
                and len(l["source"]["params"].get("strokes") or []) > counts.get(l["id"], 0)]
    check(len(drawings) == 1, f"the stroke went to {len(drawings)} drawing layers")
    stroke = drawings[-1]["source"]["params"]["strokes"][-1]
    check(max(p[0] for p in stroke) > 560 and max(p[1] for p in stroke) > 395, f"the stroke was clamped: ends at {stroke[-1][:2]}")
    check("bed_width" not in drawings[-1]["source"]["params"], "the bed was stored in the params")
    lid = drawings[-1]["id"]
    drawn = [l for l in run.call("doc.resolved", {"points": True})["layers"] if l["id"] == lid]
    far = max((p[0] for path in drawn[0]["paths"] for p in path["points"]), default=0.0) if drawn else 0.0
    check(far > 560, f"the drawing resolved clamped: its largest x is {far}")
    run.key("Escape")
    run.shot("docbed-a2-stroke")
    notes.append(f"a Draw stroke on A2 kept to x {max(p[0] for p in stroke):.0f}, y {max(p[1] for p in stroke):.0f}")

    # -- back to the AxiDraw's bed: the select, then undo and redo ---------------------------------------------------------------
    # The stroke's steps (a new drawing layer is one, and the app may give it the current pen as another).
    for _ in range(rev_of(run) - rev):
        run.call("app.command", {"id": "edit.undo"})
    try:
        wait("the stroke undone", lambda: doc_state(run)["project"]["layers"] == layers_before, timeout=15)
    except Failed:
        now = doc_state(run)["project"]["layers"]
        diffs = []
        for x, y in zip(layers_before, now):
            for k in sorted(set(x) | set(y)):
                if x.get(k) != y.get(k):
                    diffs.append((x.get("id"), k, str(x.get(k))[:200], str(y.get(k))[:200]))
        raise Failed(f"the undo did not restore the layers: {len(layers_before)} -> {len(now)} layers, stroke steps {stroke_steps}, differences {diffs[:4]}")
    run.call("app.command", {"id": "axibridge.plot"})
    wait("the workspace again", lambda: (lambda p: p and p["plan"])(plot(run)), timeout=60)
    rev = rev_of(run)
    g["pick_from_select"](run, show_in_column(g, run, A2)[1], AXIDRAW)
    wait_rev(g, run, rev, "the AxiDraw's bed again")
    check(bed_of(run) == {"width": 300.0, "height": 218.0}, f"bed: {bed_of(run)}")
    run.call("app.command", {"id": "edit.undo"})
    wait("undo: A2 again", lambda: bed_of(run)["width"] == 594.0, timeout=15)
    run.call("app.command", {"id": "edit.redo"})
    wait("redo: the AxiDraw's bed", lambda: bed_of(run)["width"] == 300.0, timeout=15)
    wait("the canvas on the AxiDraw's bed", lambda: (run.call("doc.resolved").get("bed") or {}).get("width") == 300.0, timeout=30)
    run.click(*g["centre"](show_in_column(g, run, "Close")[1]))
    wait("the workspace closed", lambda: plot(run) is None, timeout=10)
    notes.append("back to 300 x 218 through the select; undo and redo across it")
    return "; ".join(notes)
