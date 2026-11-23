"""Step 14t of check.py (document mode): the tools and library left over (branch native/toolsmore).

The Pen's own Subtract (a finished path bites into the selected pen layer as a shape op, one undo step; with nothing
to bite into the draft is kept), Sketch mode (a freehand loop fitted into a closed pen subpath, Detail refits it as one
more undo step), the knife across a closed curve, a brush merged into a drawing layer's own effects and Replace all
effects, Show only this layer (Alt-click on an eye, one step, and back), stars narrowing New Layer and Add effect,
keyboard steps in the Module Library, a preset loaded in a bench, the gallery capturing an animation frame and a group,
Fill on the timeline's frame, usage counted for an agent's change, and the status bar's zoom (Fit, Print Size 100 %).
Kept apart from check.py so branches that each add a step merge without touching each other; it makes and removes
what it needs on a new document.
"""

import math
import os


def sq(x, y, w):
    c = lambda a, b: {"x": a, "y": b, "in_handle": None, "out_handle": None}  # noqa: E731
    return {"anchors": [c(x, y), c(x + w, y), c(x + w, y + w), c(x, y + w)], "closed": True}


def circle(cx, cy, r):
    k = 0.5522847498 * r
    a = lambda x, y, i, o: {"x": x, "y": y, "in_handle": i, "out_handle": o, "join": "symmetric"}  # noqa: E731
    return {"anchors": [a(cx + r, cy, [0, -k], [0, k]), a(cx, cy + r, [k, 0], [-k, 0]),
                        a(cx - r, cy, [0, k], [0, -k]), a(cx, cy - r, [-k, 0], [k, 0])], "closed": True}


def step_toolsmore(run, g):
    check, centre, to_screen, one_step, wait = g["check"], g["centre"], g["to_screen"], g["one_step"], g["wait"]
    find, row_of, eye_of, in_dialog = g["find"], g["row_of"], g["eye_of"], g["in_dialog"]
    tool = lambda s: s["canvas"]["tool"]  # noqa: E731
    layers = lambda: run.engine.project()["layers"]  # noqa: E731
    layer = lambda i: run.engine.layer(i)  # noqa: E731
    notes = []

    def add(module, params, name):
        run.call("doc.apply", {"op": "add_generator_layer", "module": module, "params": params})
        lid = layers()[-1]["id"]
        run.call("doc.apply", {"op": "patch_layer", "id": lid, "patch": {"name": name}})
        return lid

    def select(name, lid):
        state = run.settled(lambda s: find(s, "Layers", name), f"`{name}` in the Layers panel")
        run.click(*centre(row_of(state, "Layers", name)))
        return run.settled(lambda s: s["selected"] == [lid], f"`{name}` selected")

    def to_select():
        run.key("Escape")
        run.key("V")
        return run.settled(lambda s: tool(s)["name"] == "select", "the Select tool")

    def clear_selection():
        state = to_select()
        run.click(*to_screen(state, 290.0, 212.0))
        return run.settled(lambda s: s["selected"] == [], "empty paper clears the selection")

    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not layers(), "a new, empty document")
    square = add("pen", {"subpaths": [sq(40.0, 40.0, 60.0)]}, "TM square")
    run.settled(lambda s: s["pending"] == 0 and s["canvas"]["lines"]["vertices"] >= 5, "the square drawn")

    # -- the Pen's own Subtract ------------------------------------------------------------------------------------
    state = select("TM square", square)
    run.key("P")
    state = run.settled(lambda s: tool(s)["name"] == "pen", "P takes the Pen")
    # The canvas's tool takes its own keys with the pointer over the canvas (the row click left it on the panel).
    run.call("ui.move", {"x": to_screen(state, 150.0, 150.0)[0], "y": to_screen(state, 150.0, 150.0)[1]})
    run.key("E")
    state = run.settled(lambda s: tool(s)["subtract"], "E turns Subtract on in the Pen")
    for p in ((55.0, 55.0), (85.0, 55.0), (70.0, 85.0)):
        run.click(*to_screen(state, *p))
    run.settled(lambda s: tool(s)["draft"] == 3, "three anchors of the bite")
    run.shot("tm-pen-subtract-draft")
    rev = run.engine.rev()
    run.key("Enter", shift=True)
    wait("the bite stored as a shape op", lambda: layer(square)["source"].get("generator") == "shape")
    one_step(run, rev, "the pen's subtract")
    ops = layer(square)["source"]["params"]["ops"]
    check(len(ops) == 2 and ops[0]["mode"] == "add" and ops[1]["mode"] == "subtract" and len(ops[1]["anchors"]) == 3,
          f"the converted layer's ops: {[(o['kind'], o['mode'], len(o.get('anchors', []))) for o in ops]}")
    run.settled(lambda s: True, "the app to settle")
    run.shot("tm-pen-subtract-stored")
    run.call("app.command", {"id": "edit.undo"})
    wait("one undo: the pen layer back", lambda: layer(square)["source"].get("generator") == "pen")
    # Subtract with nothing to bite into: refused, and the anchors stay the user's.
    clear_selection()
    n = len(layers())
    run.key("P")
    state = run.settled(lambda s: tool(s)["name"] == "pen" and tool(s)["subtract"], "the Pen, still subtracting")
    run.click(*to_screen(state, 200.0, 40.0))
    run.click(*to_screen(state, 240.0, 40.0))
    run.settled(lambda s: tool(s)["draft"] == 2, "two anchors")
    run.key("Enter")
    state = run.settled(lambda s: "nothing to bite into" in s["status"] and tool(s)["draft"] == 2, "the refusal, the draft kept")
    check(len(layers()) == n, "a refused subtract stored something")
    run.key("Escape")
    run.call("app.command", {"id": "axibridge.tool_subtract"})
    run.settled(lambda s: not tool(s)["subtract"], "Subtract off")
    notes.append("pen subtract: one step converting to a shape op, undone; refused with nothing selected, draft kept")

    # -- pen editing as Ian may use it, on a moved layer and then inside a moved group ----------------------------
    corner = lambda x, y: {"x": x, "y": y, "in_handle": None, "out_handle": None, "join": "corner"}  # noqa: E731
    path = add("pen", {"subpaths": [{"anchors": [corner(30.0, 120.0), corner(70.0, 120.0), corner(110.0, 120.0)], "closed": False}]}, "TM path")
    run.call("doc.apply", {"op": "patch_layer", "id": path, "patch": {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 10.0, "f": 5.0}}})
    anchors = lambda: layer(path)["source"]["params"]["subpaths"][0]["anchors"]  # noqa: E731
    xy = lambda: [(round(a["x"], 1), round(a["y"], 1)) for a in anchors()]  # noqa: E731

    def pen_on(offset):
        select("TM path", path)
        run.key("P")
        return run.settled(lambda s: tool(s)["name"] == "pen" and tool(s)["pen"]["target"] == path and len(tool(s)["pen"]["subpaths"]) == 1, "the Pen on TM path")

    def stepped(what, rev, probe):
        wait(what, probe)
        one_step(run, rev, what)

    ox, oy = 10.0, 5.0
    state = pen_on((ox, oy))
    # Auto Add: a click on the line adds an anchor where it was clicked (in the layer's own frame).
    rev = run.engine.rev()
    run.click(*to_screen(state, 50.0 + ox, 120.0 + oy))
    stepped("Auto Add: an anchor added on the line", rev, lambda: len(anchors()) == 4)
    check(abs(anchors()[1]["x"] - 50.0) < 0.6 and abs(anchors()[1]["y"] - 120.0) < 0.6, f"the added anchor (moved layer): {xy()}")
    # A click on that inner anchor selects it (Ian, 2026-11-23, Q1: no longer Auto Delete); Delete removes it.
    state = run.settled(lambda s: len(tool(s)["pen"]["subpaths"][0]["anchors"]) == 4, "the overlay shows four anchors")
    rev = run.engine.rev()
    run.click(*to_screen(state, 50.0 + ox, 120.0 + oy))
    run.settled(lambda s: tool(s)["pen"]["selected"] == [[0, 1]], "a click on the inner anchor selects it")
    check(run.engine.rev() == rev and len(anchors()) == 4, "a click on the inner anchor changed the path")
    run.key("Delete")
    stepped("Delete: the selected inner anchor removed", rev, lambda: len(anchors()) == 3)
    # Convert Point: an Alt-drag on an anchor pulls out smooth handles.
    state = run.settled(lambda s: len(tool(s)["pen"]["subpaths"][0]["anchors"]) == 3, "three anchors again")
    rev = run.engine.rev()
    at = to_screen(state, 70.0 + ox, 120.0 + oy)
    tip = to_screen(state, 80.0 + ox, 128.0 + oy)
    g["pen_drag"](run, at, (tip[0] - at[0], tip[1] - at[1]), alt=True)
    g["pen_release"](run, tip)
    wait("Convert Point: the anchor gets handles", lambda: anchors()[1]["out_handle"] is not None)
    run.settled(lambda s: not tool(s)["pen"]["live"], "the Convert Point drag ended")
    h = anchors()[1]["out_handle"]
    # A drag is one coalesced run: one undo takes it all back, redo brings it again.
    run.call("app.command", {"id": "edit.undo"})
    wait("one undo takes the whole Convert Point drag back", lambda: anchors()[1]["out_handle"] is None)
    run.call("app.command", {"id": "edit.redo"})
    wait("redo: the handles again", lambda: anchors()[1]["out_handle"] == h)
    check(abs(h[0] - 10.0) < 0.6 and abs(h[1] - 8.0) < 0.6, f"Convert Point's handle in the layer's frame: {h}")
    # Continue the line from its end: a press on the open end, one more click, Enter.
    state = run.settled(lambda s: tool(s)["pen"]["subpaths"][0]["anchors"][1] is not None, "the overlay follows")
    rev = run.engine.rev()
    run.click(*to_screen(state, 110.0 + ox, 120.0 + oy))
    run.settled(lambda s: "continuing" in s["status"], "a press on the end continues the line")
    run.click(*to_screen(state, 130.0 + ox, 140.0 + oy))
    run.key("Enter")
    stepped("the line continued", rev, lambda: len(anchors()) == 4 and len(layer(path)["source"]["params"]["subpaths"]) == 1)
    check(abs(anchors()[-1]["x"] - 130.0) < 0.6 and abs(anchors()[-1]["y"] - 140.0) < 0.6, f"the continued end: {xy()}")
    # Cmd marquee around one anchor, then Delete.
    state = pen_on((ox, oy))
    rev = run.engine.rev()
    m0, m1 = to_screen(state, 104.0 + ox, 114.0 + oy), to_screen(state, 116.0 + ox, 126.0 + oy)
    g["pen_drag"](run, m0, (m1[0] - m0[0], m1[1] - m0[1]), command=True)
    g["pen_release"](run, m1)
    run.key("Delete")
    stepped("Cmd marquee and Delete: the anchor removed", rev, lambda: len(anchors()) == 3)
    check(all(abs(a["x"] - 110.0) > 1 for a in anchors()), f"the marqueed anchor is still there: {xy()}")
    to_select()
    # Inside a moved group: the layer's frame is the group's times its own.
    run.call("doc.apply", {"op": "group_targets", "targets": [{"kind": "layer", "id": path}], "name": "TM pen group"})
    pg = run.engine.project()["groups"][-1]["id"]
    run.engine.request("PATCH", f"/api/compose/groups/{pg}", {"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 5.0, "f": 10.0}})
    gx, gy = ox + 5.0, oy + 10.0
    state = run.settled(lambda s: find(s, "Layers", "TM pen group"), "the pen group's row")
    if not find(state, "Layers", "TM path"):
        grow = row_of(state, "Layers", "TM pen group")
        run.click(grow["x"] - 29, centre(grow)[1])  # the group's disclosure (check.py's layer operations)
        run.settled(lambda s: find(s, "Layers", "TM path"), "the pen group open")
    state = pen_on((gx, gy))
    rev = run.engine.rev()
    a0, a1 = anchors()[0], anchors()[1]
    arm = lambda a, k: (a["x"] + (a[k] or [0, 0])[0], a["y"] + (a[k] or [0, 0])[1])  # noqa: E731
    on_curve = g["cubic_mid"]((a0["x"], a0["y"]), arm(a0, "out_handle"), arm(a1, "in_handle"), (a1["x"], a1["y"]))
    run.click(*to_screen(state, on_curve[0] + ox + 5.0, on_curve[1] + oy + 10.0))
    stepped("Auto Add inside the moved group", rev, lambda: len(anchors()) == 4)
    mid = anchors()[1]
    check(abs(mid["x"] - on_curve[0]) < 0.6 and abs(mid["y"] - on_curve[1]) < 0.6, f"the anchor added in the group, in the layer's frame: {xy()} (clicked {on_curve})")
    to_select()
    run.call("doc.apply", {"op": "delete_targets", "targets": [{"kind": "group", "id": pg}]})
    notes.append("pen editing: Auto Add, click-select + Delete, Convert Point, continue from the end, Cmd marquee + Delete on a moved layer, Auto Add in a moved group, each one step")

    # -- Sketch then fit, and Detail ------------------------------------------------------------------------------
    clear_selection()
    run.key("P")
    state = run.settled(lambda s: tool(s)["name"] == "pen" and any(t["text"] == "Sketch" for t in s["texts"]), "the Pen's modes")
    run.click(*centre([t for t in state["texts"] if t["text"] == "Sketch"][-1]))
    state = run.settled(lambda s: tool(s)["sketch"]["on"] and any(t["text"] == "Detail" for t in s["texts"]), "Sketch mode and its Detail")
    rev, n = run.engine.rev(), len(layers())
    cx, cy, r = 200.0, 130.0, 28.0
    pts = [to_screen(state, cx + r * math.cos(2 * math.pi * i / 48), cy + 0.7 * r * math.sin(2 * math.pi * i / 48)) for i in range(49)]
    run.call("ui.click", {"x": pts[0][0], "y": pts[0][1], "hold": True})
    for p in pts[1:]:
        run.call("ui.move", {"x": p[0], "y": p[1]})
    run.call("ui.release", {"x": pts[-1][0], "y": pts[-1][1]})
    wait("the sketch stored as a new pen layer", lambda: len(layers()) == n + 1)
    one_step(run, rev, "the sketch")
    sketched = layers()[-1]
    subs = sketched["source"]["params"]["subpaths"]
    check(sketched["source"]["generator"] == "pen" and len(subs) == 1 and subs[0]["closed"] and subs[0].get("kind") == "bezier",
          f"the sketch's subpath: {subs}")
    fitted = len(subs[0]["anchors"])
    xs = [a["x"] for a in subs[0]["anchors"]]
    check(abs(min(xs) - (cx - r)) < 1.5 and abs(max(xs) - (cx + r)) < 1.5, f"the fit's extent {min(xs):.2f}..{max(xs):.2f}")
    state = run.settled(lambda s: tool(s)["sketch"]["refittable"], "the sketch refittable")
    run.shot("tm-sketch")
    # Detail to its left end (fewest anchors): a press at the slider's start.
    label = [t for t in state["texts"] if t["text"] == "Detail"][-1]
    rev = run.engine.rev()
    run.click(label["x"] + label["w"] + 10, centre(label)[1])
    wait("the refit stored", lambda: len(layer(sketched["id"])["source"]["params"]["subpaths"][0]["anchors"]) != fitted or None, timeout=10)
    state = run.settled(lambda s: tool(s)["sketch"]["refits"] >= 1, "the refit counted")
    coarse = len(layer(sketched["id"])["source"]["params"]["subpaths"][0]["anchors"])
    check(coarse < fitted, f"Detail at its start did not thin the fit: {fitted} -> {coarse} anchors")
    run.shot("tm-sketch-refit")
    to_select()
    run.call("app.command", {"id": "edit.undo"})
    wait("one undo takes every refit back", lambda: len(layer(sketched["id"])["source"]["params"]["subpaths"][0]["anchors"]) == fitted)
    run.call("app.command", {"id": "edit.undo"})
    wait("a second undo takes the sketch away", lambda: len(layers()) == n)
    notes.append(f"sketch: closed loop fitted to {fitted} anchors in one step; Detail 0 refit to {coarse}, one step")
    # Back to Bézier for the rest (the mode is the window's).
    run.key("P")
    state = run.settled(lambda s: any(t["text"] == "Bézier" for t in s["texts"]), "the Pen's modes")
    run.click(*centre([t for t in state["texts"] if t["text"] == "Bézier"][-1]))
    run.settled(lambda s: not tool(s)["sketch"]["on"], "Bézier again")
    to_select()

    # -- the knife across a closed curve ------------------------------------------------------------------------
    ring = add("pen", {"subpaths": [circle(150.0, 170.0, 20.0)]}, "TM circle")
    state = select("TM circle", ring)
    run.key("K")
    state = run.settled(lambda s: tool(s)["name"] == "knife", "K takes the knife")
    rev = run.engine.rev()
    a, b = to_screen(state, 120.0, 172.0), to_screen(state, 180.0, 172.0)
    run.drag(a[0], a[1], b[0], b[1], steps=12)
    wait("the cut stored", lambda: len(layer(ring)["source"]["params"]["subpaths"]) == 2)
    one_step(run, rev, "the knife cut")
    pieces = layer(ring)["source"]["params"]["subpaths"]
    check(all(not p["closed"] for p in pieces), "a cut circle kept a closed piece")
    ends = [p["anchors"][i] for p in pieces for i in (0, -1)]
    check(all(abs(e["y"] - 172.0) < 0.05 for e in ends), f"the cut ends are not on the cut line: {[round(e['y'], 3) for e in ends]}")
    run.shot("tm-knife-circle")
    to_select()
    notes.append("knife: a closed curve cut into two open pieces, ends on the line, one step")

    # -- a brush merged into a drawing layer's own effects ---------------------------------------------------------
    drawing = add("drawing", {"strokes": [[[20.0, 190.0, 0.0], [60.0, 200.0, 0.5], [90.0, 185.0, 1.0]]]}, "TM drawing")
    run.call("doc.apply", {"op": "patch_layer", "id": drawing, "patch": {"effects": [{"effect": "offset_fill", "enabled": True, "params": {}}]}})
    def brush_face():
        state = run.settled(lambda s: tool(s)["name"] == "draw" and any(t["text"] == "Brush" for t in s["texts"]), "Draw's Brush select")
        lab = [t for t in state["texts"] if t["text"] == "Brush"][-1]
        return min([t for t in state["texts"] if abs(centre(t)[1] - centre(lab)[1]) < 6 and t["x"] > lab["x"] + lab["w"]], key=lambda t: t["x"])
    # The brush is the window's (an earlier step may have left one): plain first, with nothing selected.
    clear_selection()
    run.key("N")
    face = brush_face()
    if face["text"] != "plain":
        g["pick_from_select"](run, face, "plain")
        run.settled(lambda s: brush_face()["text"] == "plain", "the plain brush")
    select("TM drawing", drawing)
    face = brush_face()
    rev = run.engine.rev()
    g["pick_from_select"](run, face, "tube")
    wait("the brush merged", lambda: [e["effect"] for e in layer(drawing)["effects"]] == ["fat_tube", "offset_fill"])
    one_step(run, rev, "the brush")
    state = run.settled(lambda s: any(t["text"] == "Replace all effects" for t in s["texts"]), "Replace all effects offered")
    run.shot("tm-brush-merged")
    run.click(*centre([t for t in state["texts"] if t["text"] == "Replace all effects"][-1]))
    wait("Replace all effects", lambda: [e["effect"] for e in layer(drawing)["effects"]] == ["fat_tube"])
    run.call("app.command", {"id": "edit.undo"})
    wait("undo: the merge again", lambda: [e["effect"] for e in layer(drawing)["effects"]] == ["fat_tube", "offset_fill"])
    to_select()
    notes.append("brush tube merged before the layer's offset_fill (one step); Replace all effects leaves fat_tube alone")

    # -- Show only this layer ------------------------------------------------------------------------------------
    state = run.settled(lambda s: find(s, "Layers", "TM drawing"), "the drawing's row")
    rev = run.engine.rev()
    run.click(*eye_of(row_of(state, "Layers", "TM drawing")), alt=True)
    wait("only the drawing shown", lambda: [l["visible"] for l in layers()] == [l["id"] == drawing for l in layers()])
    one_step(run, rev, "Show only this layer")
    run.settled(lambda s: True, "the app to settle")
    run.shot("tm-show-only")
    rev = run.engine.rev()
    run.click(*eye_of(row_of(run.inspect(), "Layers", "TM drawing")), alt=True)
    wait("every eye back", lambda: all(l["visible"] for l in layers()))
    one_step(run, rev, "the eyes back")
    notes.append("Show only: one step there, one step back")

    # -- stars narrow New Layer and Add effect; keyboard steps in the library ----------------------------------------
    # Another step may have starred generators of its own: the absent one is one nobody starred.
    starred = {p["module"] for p in run.call("library.list")["preferences"] if p["kind"] == "source" and p.get("starred")}
    sources = run.call("doc.catalog")["modules"]["sources"]
    other = next(m["label"] for m in sources if m["id"] in ("lissajous", "grid", "rectangle", "flow_field") and m["id"] not in starred)
    run.call("library.change", {"change": "preference", "kind": "source", "module": "polygon", "starred": True})
    run.call("library.change", {"change": "preference", "kind": "effect", "module": "hatch_fill", "starred": True})
    run.settled(lambda s: True, "the app to settle")
    # New Layer is the catalogue since uiplot (Z3): it opens on Starred while anything is starred, and its Show
    # select lists every generator again.
    labels = lambda s: [label for _, label in g["catalogue_rows"](s)]  # noqa: E731
    state = g["open_catalogue"](run)
    state = run.settled(lambda s: s["library"]["modules"]["filter"] == "Starred" and "Polygon / star" in labels(s), "New Layer lists the starred generator")
    check(other not in labels(state), f"New Layer lists the unstarred {other} while Starred is on")
    run.shot("tm-new-layer-starred")
    face = min(in_dialog(state, "Starred"), key=lambda t: t["y"])
    g["pick_from_select"](run, face, "All")
    state = run.settled(lambda s: other in labels(s), "All lists every generator")
    close = [t for t in state["texts"] if t["text"] == "Close" and t["layer"] not in ("Background", "Middle")]
    run.click(*centre(close[-1]))
    run.settled(lambda s: not s["library"]["modules"]["open"], "New Layer closed")
    state = select("TM drawing", drawing)
    # Add effect sits after the stack: scrolled into view first.
    run.settled(lambda s: True, "the inspector built")
    _, addfx = g["reveal"](run, "Add effect (starred)")
    run.click(*centre(addfx))
    state = run.settled(lambda s: [t for t in s["texts"] if t["text"] == "All effects…"], "the starred list")
    popup = [t["text"] for t in state["texts"] if t["layer"] not in ("Background", "Middle")]
    check("Hatch fill" in popup and "Eyelets" not in popup, f"Add effect's starred list: {popup}")
    run.click(*centre([t for t in state["texts"] if t["text"] == "All effects…"][-1]))
    state = run.settled(lambda s: s["library"]["modules"]["open"] and s["library"]["modules"]["kind"] == "effect", "All effects… opens the library's Effects")
    first = state["library"]["modules"]["selected"]
    run.key("ArrowDown")
    state = run.settled(lambda s: s["library"]["modules"]["selected"] not in (None, first), "ArrowDown steps the list")
    second = state["library"]["modules"]["selected"]
    run.key("ArrowUp")
    run.settled(lambda s: s["library"]["modules"]["selected"] == first, "ArrowUp steps back")
    run.shot("tm-library-keys")
    close = [t for t in run.inspect()["texts"] if t["text"] == "Close" and t["layer"] not in ("Background", "Middle")]
    run.click(*centre(close[-1]))
    run.settled(lambda s: not s["library"]["modules"]["open"], "the library closed")
    for kind, module in (("source", "polygon"), ("effect", "hatch_fill")):
        run.call("library.change", {"change": "preference", "kind": kind, "module": module, "starred": False})
    notes.append(f"stars: New Layer Starred/All, Add effect starred + All effects…; library keys {first} -> {second} -> {first}")

    # -- usage counted for an agent's change -------------------------------------------------------------------
    def uses(module):
        prefs = [p for p in run.call("library.list")["preferences"] if p["kind"] == "source" and p["module"] == module]
        return prefs[0]["use_count"] if prefs else 0
    before = uses("lissajous")
    run.call("doc.apply", {"op": "add_generator_layer", "module": "lissajous", "params": {}})
    wait("an agent's new layer counted as a use", lambda: uses("lissajous") == before + 1)
    liss = layers()[-1]["id"]
    run.call("doc.apply", {"op": "patch_layer", "id": liss, "patch": {"name": "TM lissajous"}})

    # -- a preset loaded in the bench ---------------------------------------------------------------------------
    defaults = next(m for m in run.call("doc.catalog")["modules"]["sources"] if m["id"] == "lissajous")["defaults"]
    key = next(k for k, v in defaults.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and k != "seed")
    value = defaults[key] + 1 if isinstance(defaults[key], int) else round(defaults[key] * 1.5 + 0.5, 3)
    made = run.call("library.change", {"change": "create", "kind": "source", "module": "lissajous", "name": "TM figure", "params": {**defaults, key: value}})
    select("TM lissajous", liss)
    run.call("app.command", {"id": "axibridge.open_bench"})
    state = run.settled(lambda s: g["bench_texts"](s, "Preset"), "the bench offers presets", timeout=30)
    lab = g["bench_texts"](state, "Preset")[0]
    face = min([t for t in state["texts"] if abs(centre(t)[1] - centre(lab)[1]) < 6 and t["x"] > lab["x"] + lab["w"]], key=lambda t: t["x"])
    g["pick_from_select"](run, face, "TM figure")
    run.settled(lambda s: g["bench_texts"](s, "preset TM figure loaded"), "the preset loaded")
    run.shot("tm-bench-preset")
    n = len(layers())
    # The bench was reopened from the layer: Update is its main action since 2026-11-23 (J12 B); Keep as new adds one.
    g["bench_click"](run, "Keep as new")
    wait("the kept layer", lambda: len(layers()) == n + 1, timeout=30)
    kept = layers()[-1]["source"]["params"]
    check(kept.get(key) == value, f"the kept layer's {key}: {kept.get(key)}, the preset's {value}")
    g["bench_click"](run, "Close")
    run.settled(lambda s: any(t["text"] == "Layers" for t in s["texts"]) and not s.get("workbench") and g["panel_rect"](s, "Inspector"), "the document's panels back")
    run.call("library.change", {"change": "delete", "id": made["id"]})
    notes.append(f"bench preset: {key} = {value} loaded and kept; agent use counted")

    # -- the gallery: an animation frame and a group; Fill on the frame --------------------------------------------
    # A rectangle generator (the Rust engine tweens generators; a pen layer's tween waits for Python).
    rect = add("rectangle", {"width": 60, "height": 60}, "TM rect")
    run.call("doc.apply", {"op": "animate_layer", "id": rect})
    master = next(l for l in layers() if l["source"]["type"] == "tween")
    key_b = next(l["id"] for l in layers() if l.get("animation_owner_id") == master["id"] and l["id"] != rect)
    tb = layer(key_b)["transform"]
    # Key B half as large again and moved: the frame at t=1 is 1.5 times key A's size.
    run.engine.request("PATCH", f"/api/layers/{key_b}", {"transform": {**tb, "a": 1.5, "d": 1.5, "e": tb["e"] + 60.0}})
    run.call("doc.timeline", {"t": 1.0})
    g["timeline_at"](run, 1.0, "the frame at t=1")
    drawn = [p for path in run.engine.paths_of(master["id"]) for p in path["points"]]
    saved = run.call("gallery.save", {"layer_id": master["id"], "master_t": 1.0, "name": "TM frame"})
    item = next(i for i in run.call("gallery.list")["items"] if i["id"] == saved["id"])
    want = (max(p[0] for p in drawn) - min(p[0] for p in drawn), max(p[1] for p in drawn) - min(p[1] for p in drawn))
    got = (item["width_mm"], item["height_mm"])
    check(abs(got[0] - want[0]) < 0.05 and abs(got[1] - want[1]) < 0.05, f"the frame's capture {got} vs the drawing at t=1 {want}")
    # The same layer captured at t=0 is key A's size: the capture follows the frame asked for.
    at0 = run.call("gallery.save", {"layer_id": master["id"], "master_t": 0.0, "name": "TM frame 0"})
    w0 = next(i for i in run.call("gallery.list")["items"] if i["id"] == at0["id"])["width_mm"]
    run.call("doc.timeline", {"t": 0.0})
    g["timeline_at"](run, 0.0, "the frame at t=0")
    d0 = [p[0] for path in run.engine.paths_of(master["id"]) for p in path["points"]]
    check(abs(w0 - (max(d0) - min(d0))) < 0.05 and abs(w0 - got[0]) > 1.0,
          f"the capture at t=0 is {w0:.2f} mm wide, the drawing at t=0 {max(d0) - min(d0):.2f}, at t=1 {got[0]:.2f}")
    run.call("doc.timeline", {"t": 1.0})
    g["timeline_at"](run, 1.0, "the frame at t=1 again")
    # Fill on the frame shown: inside the rectangle as it is drawn at t=1.
    x0, x1 = min(p[0] for p in drawn), max(p[0] for p in drawn)
    y0, y1 = min(p[1] for p in drawn), max(p[1] for p in drawn)
    run.key("G")
    state = run.settled(lambda s: tool(s)["name"] == "fill", "G takes Fill")
    hx, hy = to_screen(state, (x0 + x1) / 2, (y0 + y1) / 2)
    run.call("ui.move", {"x": hx, "y": hy})
    run.settled(lambda s: (tool(s)["fill"]["candidate"] or {}).get("rings") == 1, "the frame's square under the pointer", timeout=20)
    n = len(layers())
    run.click(hx, hy)
    wait("the face of the frame stored", lambda: len(layers()) == n + 1)
    face_xs = [a["x"] for a in layers()[-1]["source"]["params"]["subpaths"][0]["anchors"]]
    check(abs(min(face_xs) - x0) < 0.1 and abs(max(face_xs) - x1) < 0.1, f"the frame's face spans {min(face_xs):.2f}..{max(face_xs):.2f}, not the frame's {x0:.2f}..{x1:.2f}")
    rest_xs = [p[0] for path in run.engine.paths_of(rect) or [] for p in path["points"]]
    check(not rest_xs or abs(min(rest_xs) - x0) > 10, "the frame at t=1 is where key A is: nothing moved")
    run.shot("tm-fill-frame")
    to_select()
    run.call("doc.timeline", {"t": None})
    # A group as one asset.
    run.call("doc.apply", {"op": "group_targets", "targets": [{"kind": "layer", "id": ring}, {"kind": "layer", "id": drawing}], "name": "TM group"})
    gid = run.engine.project()["groups"][-1]["id"]
    saved = run.call("gallery.save", {"group_id": gid})
    item = next(i for i in run.call("gallery.list")["items"] if i["id"] == saved["id"])
    check(item["name"] == "TM group", f"the group's asset: {item['name']}")
    for aid in [i["id"] for i in run.call("gallery.list")["items"] if i["name"].startswith("TM ")]:
        run.call("gallery.delete", {"id": aid})
    notes.append("gallery: the frame at t=1 captured as drawn, a group as one asset; Fill found the frame's face")

    # -- the status bar's zoom -------------------------------------------------------------------------------
    status_texts = lambda s: [t["text"] for t in s["texts"] if t["y"] > s["window"]["h"] - 40]  # noqa: E731
    run.key("0", command=True)
    run.settled(lambda s: "Fit" in status_texts(s), "the zoom field reads Fit", timeout=10)
    run.call("app.command", {"id": "canvasView.print_size"})
    state = run.settled(lambda s: "100 %" in status_texts(s), "Print Size reads 100 %", timeout=10)
    run.shot("tm-print-size")
    run.key("0", command=True)
    notes.append("zoom: Fit, Print Size 100 %")

    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not layers(), "the document emptied")
    return "; ".join(notes)
