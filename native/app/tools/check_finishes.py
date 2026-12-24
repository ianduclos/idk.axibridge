"""Step 14f0 of check.py (document mode): Finishes, a surface of Matter's on drawn shapes
(`docs/design/2026-12-23-finishes-bench.md`, branch native/finishes), one walk:

- nothing selected, or only an open line: Layer > Finishes says why it does not open;
- a rectangle and an ellipse drawn with the Shape tool, both selected: the bench shows them large, drawn by Rust, with
  the open line left out counted; another starting point; the Depth dial redraws while it moves (one try, no veil); the
  faster side's dial; an ink set to a pen of the library, whose width then counts; Surprise and Back;
- Keep as group: one undo step, a group "Grown in" of four layers light to dark on their pens, the shapes hidden, the
  library file untouched; undo brings the shapes back, redo keeps again;
- a shape moved, the kept group opened again: the bench says the shapes changed and draws them where they are now;
  Update group swaps the members in place (same ids, one step);
- saved and opened again: the same drawing, and the group still opens in its bench; with the shapes deleted it opens on
  the outlines stored at Keep and says so.

Kept apart from check.py so branches that each add a step merge without touching each other.
"""

import os


def step_finishes(run, g):
    check, centre, to_screen, one_step, wait = g["check"], g["centre"], g["to_screen"], g["one_step"], g["wait"]
    find, row_of, workbench, bench_ready = g["find"], g["row_of"], g["workbench"], g["bench_ready"]
    layers = lambda: run.engine.project()["layers"]  # noqa: E731
    groups = lambda: run.engine.project()["groups"]  # noqa: E731
    members = lambda: [l for l in layers() if l["source"].get("generator") == "finishes"]  # noqa: E731
    fin = lambda s: (s.get("workbench") or {}).get("finishes")  # noqa: E731
    command = lambda name: run.call("app.command", {"id": f"axibridge.{name}"})  # noqa: E731
    pens_file = os.path.join(run.config, "pens.json")
    library = lambda: open(pens_file, encoding="utf-8").read() if os.path.exists(pens_file) else ""  # noqa: E731
    notes = []

    def points(ids):
        return [p for l in run.engine.resolved(exact=True)["layers"] if l["id"] in ids for path in l["paths"] for p in path["points"]]

    def ready(what, probe=lambda s: True):
        return run.settled(lambda s: fin(s) and g["BENCH_READY"].match(s["status"]) and not s["workbench"]["waiting"] and probe(s), f"the finish drawn ({what})", 30)

    def pick(names):
        """The rows `names` selected: the first with a click, the others with Command."""
        state = run.settled(lambda s: all(find(s, "Layers", n) for n in names), f"{names} listed")
        for i, n in enumerate(names):
            run.click(*centre(row_of(state, "Layers", n)), **({"command": True} if i else {}))
        return run.settled(lambda s: len(s["selected"]) == len(names), f"{names} selected")

    def refused(words):
        """Finishes does not open and says `words`. The status line is a passing message (a pen library read again says
        "pens"), so it is asked again when another message covered the answer."""
        for _ in range(5):
            command("finishes")
            for _ in range(10):
                state = run.inspect()
                check(not state.get("workbench"), f"Finishes opened, though it should say `{words}`")
                if words in state["status"]:
                    return
                g["time"].sleep(0.1)
        raise g["Failed"](f"Finishes never said `{words}`: `{state['status']}`")

    run.python.request("POST", "/api/pens", {"id": "check-fine", "name": "Check fine", "color": "#205EA6", "line_diameter_mm": 0.4})
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not layers(), "a new, empty document")

    # -- nothing to finish ---------------------------------------------------------------------------------------------
    refused("select one or more layers with closed shapes")
    run.call("doc.apply", {"op": "add_generator_layer", "module": "pen", "params": {"subpaths": [{"closed": False, "anchors": [
        {"x": 20.0, "y": 200.0, "in_handle": None, "out_handle": None}, {"x": 120.0, "y": 205.0, "in_handle": None, "out_handle": None}]}]}})
    line = layers()[-1]["id"]
    run.call("doc.apply", {"op": "patch_layer", "id": line, "patch": {"name": "FI line"}})
    pick(["FI line"])
    refused("no closed shape (1 open line)")

    # -- two shapes drawn by hand --------------------------------------------------------------------------------------
    names = {}
    for tool, name, a, b in (("tool_rect", "FI bar", (30.0, 25.0), (150.0, 95.0)), ("tool_ellipse", "FI round", (185.0, 60.0), (275.0, 185.0))):
        state = run.settled(lambda s: True, "the canvas settled")
        if state["selected"]:
            run.click(*to_screen(state, 290.0, 8.0))
            state = run.settled(lambda s: not s["selected"], "nothing selected")
        before = {l["id"] for l in layers()}
        command(tool)
        state = run.settled(lambda s: s["canvas"]["tool"]["name"] == "shape", f"{tool} taken")
        run.drag(*to_screen(state, *a), *to_screen(state, *b))
        names[name] = wait(f"the {name} layer", lambda: [l["id"] for l in layers() if l["id"] not in before])[0]
        run.call("doc.apply", {"op": "patch_layer", "id": names[name], "patch": {"name": name}})
        command("tool_select")
        run.settled(lambda s: s["canvas"]["tool"]["name"] == "select" and find(s, "Layers", name), f"{name} drawn")
    shapes = [names["FI bar"], names["FI round"]]
    pick(["FI line", "FI bar", "FI round"])
    run.shot("finishes-shapes")
    before_keep = library()

    # -- the bench ------------------------------------------------------------------------------------------------------
    command("finishes")
    state = ready("the first preset")
    f = fin(state)
    check((f["shapes"], f["open"]) == (2, 1), f"the bench counts {f['shapes']} shapes and {f['open']} open lines, not 2 and 1")
    check(state["workbench"]["drawn_by"] == "rust" and f["recipe"]["preset"] == "e11", f"opened on {f['recipe'].get('preset')}, drawn by {state['workbench']['drawn_by']}")
    check(all(m > 0 for m in f["drawing"]["metres"]), f"an ink drew nothing: {f['drawing']}")
    check(any(" min" in t["text"] and "marks" in t["text"] and "1 open line left out" in t["text"] for t in state["texts"]), "no line with the marks, the time and the open line left out")
    first_ms = state["workbench"]["drawn_ms"]
    run.shot("finishes-bench")
    run.click(*centre(g["bench_texts"](state, "Slipped")[0]))
    state = ready("the second preset", lambda s: fin(s)["recipe"]["preset"] == "e12" and s["workbench"]["tries"] == 2)
    check(fin(state)["recipe"]["mark"] == f["recipe"]["mark"], "another starting point changed the mark size")
    run.shot("finishes-preset")
    # A dial redraws under the hand, in place.
    statuses, d0, d1 = g["bench_dial"](run, "Depth", 45)
    state = ready("the depth moved")
    check(float(d1) != float(d0) and state["workbench"]["tries"] == 2, f"Depth {d0} -> {d1}, {state['workbench']['tries']} tries")
    redrawn = len({s for s in statuses if g["BENCH_READY"].match(s)})
    check(redrawn >= 2, f"the drawing did not follow the drag: {statuses}")
    # The faster side: pressed at the dial's lower rim it points down (90 degrees as shown).
    lean = fin(state)["recipe"]["lean"]
    check(lean > 0, "the Slipped preset has no faster side")
    x, y, w, h = state["workbench"]["controls"]["angle"]
    run.click(x + w / 2, y + h / 2 + 9)
    want = 0.0 if fin(state)["portrait"] else 90.0
    state = ready("the faster side turned", lambda s: abs(fin(s)["recipe"]["angle"] - want) < 1e-6)
    run.shot("finishes-dials")
    # An ink on a pen of the library: its colour and its real width.
    marks = fin(state)["drawing"]["marks"][3]
    lab = g["bench_texts"](state, "Edge")
    for _ in range(12):
        if lab and centre(lab[0])[1] < state["window"]["h"] - 60:
            break
        run.call("ui.wheel", {"x": state["window"]["w"] - 160, "y": state["window"]["h"] - 200, "dx": 0, "dy": -120})
        g["time"].sleep(0.3)
        state = run.inspect()
        lab = g["bench_texts"](state, "Edge")
    check(lab, "no Edge ink row in the column")
    face = min([t for t in state["texts"] if abs(centre(t)[1] - centre(lab[0])[1]) < 7 and t["x"] > lab[0]["x"] + lab[0]["w"]], key=lambda t: t["x"])
    g["pick_from_select"](run, face, "Check fine · 0.4 mm")
    state = ready("the edge on a pen", lambda s: fin(s)["recipe"]["inks"][3]["pen_id"] == "check-fine")
    ink = fin(state)["recipe"]["inks"][3]
    check((ink["width"], ink["color"]) == (0.4, "#205EA6"), f"the ink did not take the pen's colour and width: {ink}")
    check(fin(state)["drawing"]["marks"][3] > marks, "a finer pen needs more marks")
    run.shot("finishes-ink")
    run.call("ui.wheel", {"x": state["window"]["w"] - 160, "y": state["window"]["h"] - 200, "dx": 0, "dy": 4000})
    chosen = fin(state)["recipe"]
    g["bench_click"](run, "Surprise")
    state = ready("Surprise", lambda s: s["workbench"]["tries"] == 3)
    check(fin(state)["recipe"]["mark"] == chosen["mark"] and fin(state)["recipe"]["inks"] == chosen["inks"], "Surprise moved the locked mark size or the inks")
    g["bench_click"](run, "Back")
    state = ready("Back", lambda s: fin(s)["recipe"] == chosen)
    notes.append(f"2 shapes and 1 open line left out; first drawing {first_ms:.0f} ms; preset, Depth {d0} -> {d1} ({redrawn} redraws in the drag), side, a 0.4 mm pen for the edge")

    # -- Keep, undo, redo ------------------------------------------------------------------------------------------------
    rev = run.engine.rev()
    g["bench_click"](run, "Keep as group")
    wait("the kept group", lambda: len(members()) == 4 and groups())
    one_step(run, rev, "Keep as group")
    kept, group = members(), groups()[0]
    ids = [l["id"] for l in kept]
    check(group["name"] == "Grown in" and all(l["group_id"] == group["id"] for l in kept), f"the group: {group}")
    check([l["name"] for l in kept] == ["Innermost", "Inner", "Outer", "Edge"], f"members {[l['name'] for l in kept]}")
    used = run.engine.project()["pens_used"]
    check([used[l["pen_id"]]["line_diameter_mm"] for l in kept] == [1.5, 1.0, 1.0, 0.4] and kept[3]["pen_id"] == "check-fine", f"pens {[l['pen_id'] for l in kept]}")
    check(library() == before_keep, "Keep changed the pen library file")
    hidden = lambda: [not run.engine.layer(i)["visible"] for i in shapes]  # noqa: E731
    check(hidden() == [True, True], "Keep did not hide the shapes")
    check(run.engine.layer(line)["visible"], "Keep hid the open line, which is no part of the finish")
    command_undo = lambda what: run.call("app.command", {"id": f"edit.{what}"})  # noqa: E731
    command_undo("undo")
    wait("undo takes the group back and shows the shapes", lambda: not members() and hidden() == [False, False])
    command_undo("redo")
    wait("redo keeps again", lambda: [l["id"] for l in members()] == ids and hidden() == [True, True])
    g["bench_click"](run, "Close")
    state = run.settled(lambda s: not s.get("workbench") and find(s, "Layers", "Grown in"), "the document with its group")
    run.shot("finishes-kept")
    was = points(ids)
    check(min(p[0] for p in was) > 29.9 and max(p[0] for p in was) < 275.1, "marks outside the shapes")

    # -- a shape moved, the group opened again, updated in place --------------------------------------------------------
    run.call("doc.apply", {"op": "transform_targets", "targets": [{"kind": "layer", "id": shapes[0]}], "delta": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 0, "f": 90}})
    state = run.settled(lambda s: find(s, "Layers", "Grown in"), "the group listed")
    run.click(*centre(row_of(state, "Layers", "Grown in")))
    run.settled(lambda s: s["selected"] == [group["id"]] or s["selected"], "the group selected")
    command("finishes")
    state = ready("opened again")
    f = fin(state)
    check(f["group"] == group["id"] and "changed since Keep" in (f["said"] or ""), f"the bench says `{f['said']}`")
    same = {k: v for k, v in f["recipe"].items() if k != "inks"} == {k: v for k, v in chosen.items() if k != "inks"}
    check(same and f["recipe"]["inks"][3]["pen_id"] == "check-fine", f"another recipe came back: {f['recipe']}")
    check([i["pen_id"] for i in f["recipe"]["inks"][:3]] == [None] * 3, f"the preset's inks came back as pens: {f['recipe']['inks']}")
    run.shot("finishes-again")
    rev = run.engine.rev()
    g["bench_click"](run, "Update group")
    wait("the members swapped", lambda: run.engine.rev() > rev)
    one_step(run, rev, "Update group")
    check([l["id"] for l in members()] == ids and len(groups()) == 1, "Update group did not keep the members in place")
    g["bench_click"](run, "Close")
    run.settled(lambda s: not s.get("workbench"), "the bench closed")
    now = points(ids)
    check(min(p[1] for p in now if p[0] < 160) > 114, "the moved bar's marks did not move with it")
    run.shot("finishes-updated")
    notes.append("kept as a group of four (one step), undone, redone; bar moved 90 mm, group reopened (says so), updated in place")

    # -- saved and opened again ------------------------------------------------------------------------------------------
    run.call("doc.save_as", {"name": "check-finishes", "replace": True})
    g["reopen"](run, "check-finishes", "Grown in")
    check(points(ids) == now, "the reopened document draws the finish differently")
    run.call("doc.apply", {"op": "delete_layers", "ids": shapes})
    state = run.settled(lambda s: not find(s, "Layers", "FI bar") and find(s, "Layers", "Grown in"), "the shapes deleted")
    run.click(*centre(row_of(state, "Layers", "Grown in")))
    run.settled(lambda s: s["selected"], "the group selected again")
    command("open_bench")
    state = ready("on the stored outlines")
    check("stored at Keep" in (fin(state)["said"] or ""), f"the bench says `{fin(state)['said']}`")
    run.shot("finishes-stored")
    g["bench_click"](run, "Close")
    run.settled(lambda s: not s.get("workbench"), "the bench closed")
    run.call("doc.apply", {"op": "undo"})
    wait("the shapes back", lambda: len(layers()) == 7)
    run.call("doc.save", {})
    notes.append("saved, opened again the same; shapes deleted: the bench opens on the stored outlines")
    return "; ".join(notes)
