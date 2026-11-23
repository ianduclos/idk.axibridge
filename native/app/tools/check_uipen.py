"""Step 14w of check.py (document mode): the pen and the knife as Ian decided them on 2026-11-23
(`docs/design/2026-11-23-native-ui-ideas.md`, handles Q1 to Q13; branch native/uipen).

- Q13: the tool keys V, P, N, U, K and G each take their tool.
- Q1: with the Pen on a pen layer and no key held, a click on an inner point selects it and stores nothing; Delete
  and Backspace remove the selected point (one undo step each); a click on the line still adds a point.
- Q6 C: a double click flips a point to smooth (the curvature rule's arms) and back to a corner with its arms kept,
  one step each; an Option-drag on a point still pulls out its arms (Convert Point).
- Q2 A: a Cmd-drag on a straight segment moves it with both its points, and it stays straight.
- Option and Control drag one arm alone (the point becomes a corner, the other arm stays), Cmd+Control too; a drag is
  one coalesced run (several revisions), one undo takes it back.
- Q4: a rubber band from the last point to the pointer while placing; Q3: Shift puts the next point, and a pulled
  arm, on 15-degree rays; Q5 A: a point off the bed is kept where it was put; Q7 A: Enter goes back to Select.
- Q12: the knife shows the points of the pen layer under it with nothing selected, and while a cut is dragged from
  empty paper it previews the cut, where it crosses and the pieces; the release cuts that layer (one step); a cut
  across nothing says so and stores nothing.

Kept apart from check.py so branches that each add a step merge without touching each other; it makes what it needs
on a new document.
"""

import math


def corner(x, y):
    return {"x": x, "y": y, "in_handle": None, "out_handle": None, "join": "corner"}


def angle_of(dx, dy):
    return math.degrees(math.atan2(dy, dx))


def on_fifteen(dx, dy, tol=0.6):
    a = angle_of(dx, dy)
    return abs(a / 15.0 - round(a / 15.0)) * 15.0 < tol


def step_uipen(run, g):
    check, centre, to_screen, one_step, wait = g["check"], g["centre"], g["to_screen"], g["one_step"], g["wait"]
    find, row_of, pen_drag, pen_release = g["find"], g["row_of"], g["pen_drag"], g["pen_release"]
    tool = lambda s: s["canvas"]["tool"]  # noqa: E731
    layers = lambda: run.engine.project()["layers"]  # noqa: E731
    params = lambda i: run.engine.layer(i)["source"]["params"]  # noqa: E731
    notes = []

    def add(module, p, name):
        run.call("doc.apply", {"op": "add_generator_layer", "module": module, "params": p})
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

    def over(state, p):
        """The pointer over the canvas at `p` (mm): the canvas's tool takes its keys there."""
        x, y = to_screen(state, *p)
        run.call("ui.move", {"x": x, "y": y})
        return x, y

    def in_view(state, p):
        x, y = to_screen(state, *p)
        x0, y0, x1, y1 = state["canvas"]["view"]["rect"]
        return x0 + 8 < x < x1 - 8 and y0 + 8 < y < y1 - 8

    def stepped(what, rev, probe):
        wait(what, probe)
        one_step(run, rev, what)

    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not layers(), "a new, empty document")
    path = add("pen", {"subpaths": [{"anchors": [corner(40.0, 60.0), corner(80.0, 60.0), corner(120.0, 80.0), corner(160.0, 60.0)], "closed": False}]}, "UP path")
    anchors = lambda: params(path)["subpaths"][0]["anchors"]  # noqa: E731
    run.settled(lambda s: s["pending"] == 0 and s["canvas"]["lines"]["vertices"] >= 4, "the path drawn")

    # -- Q13: the tool keys ------------------------------------------------------------------------------------------
    state = run.inspect()
    over(state, (150.0, 150.0))
    for key, name in (("P", "pen"), ("N", "draw"), ("U", "shape"), ("K", "knife"), ("G", "fill"), ("V", "select")):
        run.key(key)
        run.settled(lambda s, name=name: tool(s)["name"] == name, f"{key} takes {name}")
    notes.append("keys V P N U K G take their tools")

    # -- Q1: a click on a point selects it; Delete and Backspace remove it ------------------------------------------
    state = select("UP path", path)
    run.key("P")
    state = run.settled(lambda s: tool(s)["name"] == "pen" and tool(s)["pen"]["target"] == path, "the Pen on UP path")
    rev = run.engine.rev()
    run.click(*to_screen(state, 80.0, 60.0))
    state = run.settled(lambda s: tool(s)["pen"]["selected"] == [[0, 1]], "a click on the inner point selects it")
    check(run.engine.rev() == rev and len(anchors()) == 4, f"a click on a point changed the path: {len(anchors())} anchors")
    check("point selected" in state["status"], f"the status does not say the point is selected: `{state['status']}`")
    run.shot("uipen-point-selected")
    run.key("Delete")
    stepped("Delete removes the selected point", rev, lambda: len(anchors()) == 3)
    check(all(abs(a["x"] - 80.0) > 1 for a in anchors()), "Delete removed another point")
    run.call("app.command", {"id": "edit.undo"})
    wait("undo brings the point back", lambda: len(anchors()) == 4)
    state = run.settled(lambda s: len(tool(s)["pen"]["subpaths"][0]["anchors"]) == 4, "the overlay shows four points")
    rev = run.engine.rev()
    run.click(*to_screen(state, 120.0, 80.0))
    run.settled(lambda s: tool(s)["pen"]["selected"] == [[0, 2]], "the third point selected")
    run.key("Backspace")
    stepped("Backspace removes the selected point", rev, lambda: len(anchors()) == 3)
    run.call("app.command", {"id": "edit.undo"})
    wait("undo again", lambda: len(anchors()) == 4)
    state = run.settled(lambda s: len(tool(s)["pen"]["subpaths"][0]["anchors"]) == 4, "four points again")
    rev = run.engine.rev()
    run.click(*to_screen(state, 60.0, 60.0))
    stepped("a click on the line still adds a point", rev, lambda: len(anchors()) == 5)
    run.call("app.command", {"id": "edit.undo"})
    wait("the added point undone", lambda: len(anchors()) == 4)
    notes.append("click selects (no step), Delete and Backspace remove (one step each), a click on the line adds")

    # -- Q6 C: double click flips corner and smooth; Option still converts -------------------------------------------
    state = run.settled(lambda s: len(tool(s)["pen"]["subpaths"][0]["anchors"]) == 4, "four points before the flip")
    rev = run.engine.rev()
    run.click(*to_screen(state, 80.0, 60.0), count=2)
    stepped("a double click makes the corner smooth", rev, lambda: anchors()[1]["join"] in ("smooth", "symmetric"))
    a1 = anchors()[1]
    i, o = a1["in_handle"], a1["out_handle"]
    check(i and o, f"the smooth point has no arms: {a1}")
    cross = i[0] * o[1] - i[1] * o[0]
    check(abs(cross) < 1e-6 * math.hypot(*i) * math.hypot(*o) + 1e-9 and i[0] * o[0] + i[1] * o[1] < 0, f"the arms are not on one line through the point: {i} {o}")
    # The curvature rule: the tangent along next - previous ((120, 80) - (40, 60)), a third of each chord.
    t = angle_of(120.0 - 40.0, 80.0 - 60.0)
    check(abs(angle_of(*o) - t) < 0.01, f"the out arm is not along next - previous: {angle_of(*o):.2f} vs {t:.2f}")
    check(abs(math.hypot(*i) - 40.0 / 3) < 0.01 and abs(math.hypot(*o) - math.hypot(40.0, 20.0) / 3) < 0.01, f"the arms are not a third of each chord: {i} {o}")
    state = run.settled(lambda s: tool(s)["pen"]["smooth"][0][1], "the overlay shows it smooth")
    run.shot("uipen-double-click-smooth")
    rev = run.engine.rev()
    run.click(*to_screen(state, 80.0, 60.0), count=2)
    stepped("a second double click makes it a corner again", rev, lambda: anchors()[1]["join"] == "corner")
    check(anchors()[1]["in_handle"] == i and anchors()[1]["out_handle"] == o, f"the corner lost its arms: {anchors()[1]}")
    run.call("app.command", {"id": "edit.undo"})
    wait("undo: smooth again", lambda: anchors()[1]["join"] != "corner")
    run.call("app.command", {"id": "edit.undo"})
    wait("undo: the first corner", lambda: anchors()[1]["out_handle"] is None)
    # Option-drag on a point (Convert Point) still pulls out its arms.
    state = run.settled(lambda s: not tool(s)["pen"]["smooth"][0][1], "a corner again")
    rev = run.engine.rev()
    at = to_screen(state, 120.0, 80.0)
    tip = to_screen(state, 132.0, 86.0)
    pen_drag(run, at, (tip[0] - at[0], tip[1] - at[1]), alt=True)
    pen_release(run, tip)
    wait("Option-drag pulls out the point's arms", lambda: anchors()[2]["out_handle"] is not None)
    run.settled(lambda s: not tool(s)["pen"]["live"], "the Convert drag ended")
    run.call("app.command", {"id": "edit.undo"})
    wait("the Convert drag undone", lambda: anchors()[2]["out_handle"] is None)
    notes.append("double click: corner to smooth (curvature arms) and back (arms kept), one step each; Option-drag still converts (one undo)")

    # -- Q2 A: a straight segment moves -------------------------------------------------------------------------------
    state = run.settled(lambda s: not tool(s)["pen"]["live"], "the Pen idle")
    rev = run.engine.rev()
    mid = to_screen(state, 60.0, 60.0)
    down = to_screen(state, 60.0, 70.0)
    pen_drag(run, mid, (down[0] - mid[0], down[1] - mid[1]), command=True)
    pen_release(run, down, command=True)
    wait("a Cmd-drag on the straight segment moves it", lambda: abs(anchors()[0]["y"] - 70.0) < 0.6)
    run.settled(lambda s: not tool(s)["pen"]["live"], "the segment drag ended")
    moved = anchors()
    check(abs(moved[1]["y"] - 70.0) < 0.6 and abs(moved[0]["x"] - 40.0) < 0.6 and abs(moved[1]["x"] - 80.0) < 0.6, f"both points did not move by the drag: {moved[:2]}")
    check(moved[0]["out_handle"] is None and moved[1]["in_handle"] is None, f"the straight segment grew arms: {moved[:2]}")
    check(abs(moved[2]["y"] - 80.0) < 1e-9, "the drag moved a third point")
    run.call("app.command", {"id": "edit.undo"})
    wait("the segment move undone", lambda: abs(anchors()[0]["y"] - 60.0) < 1e-9)
    notes.append("Cmd-drag on a straight segment moved both its points 10 mm, no arms grown, one undo")

    # -- one arm alone: Option, Control, Cmd+Control -------------------------------------------------------------------
    state = run.settled(lambda s: True, "settled")
    run.click(*to_screen(state, 80.0, 60.0), count=2)
    wait("the point smooth for the arm drags", lambda: anchors()[1]["join"] != "corner")
    state = run.settled(lambda s: tool(s)["pen"]["selected"] == [[0, 1]] and tool(s)["pen"]["smooth"][0][1], "the smooth point selected, its arms shown")
    base = anchors()[1]
    for what, mods in (("Option", {"alt": True}), ("Control", {"ctrl": True}), ("Cmd+Control", {"command": True, "ctrl": True})):
        before_arms = tool(run.inspect())["pen"]["arms"]
        o = base["out_handle"]
        tip = to_screen(state, 80.0 + o[0], 60.0 + o[1])
        to = to_screen(state, 80.0 + o[0] + 6.0, 60.0 + o[1] - 9.0)
        rev = run.engine.rev()
        pen_drag(run, tip, (to[0] - tip[0], to[1] - tip[1]), **mods)
        pen_release(run, to)
        wait(f"{what}-drag moves the out arm alone", lambda: anchors()[1]["out_handle"] != o)
        run.settled(lambda s: not tool(s)["pen"]["live"], f"the {what} drag ended")
        got = anchors()[1]
        check(abs(got["out_handle"][0] - (o[0] + 6.0)) < 0.6 and abs(got["out_handle"][1] - (o[1] - 9.0)) < 0.6, f"{what}: the out arm went to {got['out_handle']}, not {o} + (6, -9)")
        check(got["in_handle"] == base["in_handle"], f"{what}: the in arm moved too: {got['in_handle']} vs {base['in_handle']}")
        check(got["join"] == "corner", f"{what}: the point is still {got['join']}, the pair not broken")
        if mods.get("ctrl"):
            check(tool(run.inspect())["pen"]["arms"] == before_arms + 1, f"{what}: the drag was not this app's arm drag")
        if what == "Control":
            run.shot("uipen-control-arm")
        run.call("app.command", {"id": "edit.undo"})
        wait(f"the {what} drag undone", lambda: anchors()[1]["out_handle"] == o)
        state = run.settled(lambda s: tool(s)["pen"]["smooth"][0][1] and tool(s)["pen"]["selected"] == [[0, 1]], "smooth and selected again")
    run.call("app.command", {"id": "edit.undo"})
    wait("the flip undone", lambda: anchors()[1]["join"] == "corner")
    notes.append("Option, Control and Cmd+Control drag one arm alone (corner, the other arm kept), one undo each")
    to_select()

    # -- placing: the rubber band, Shift on 15 degrees, a point off the bed, back to Select ----------------------------
    state = run.inspect()
    run.click(*to_screen(state, 290.0, 212.0))
    run.settled(lambda s: s["selected"] == [], "empty paper clears the selection")
    over(state, (150.0, 150.0))
    run.key("P")
    state = run.settled(lambda s: tool(s)["name"] == "pen", "P on empty paper")
    p0 = (40.0, 150.0)
    run.click(*to_screen(state, *p0))
    run.settled(lambda s: tool(s)["draft"] == 1, "the first point")
    hover = to_screen(state, 80.0, 158.0)
    run.call("ui.move", {"x": hover[0], "y": hover[1]})
    run.settled(lambda s: True, "the hover painted")
    picture = run.shot("uipen-rubber-band")
    band = g["blueness_along"](picture, state["window"]["w"], to_screen(state, *p0), hover, samples=11, reach=2)
    check(sum(1 for v in band if v > 80) >= 4, f"no rubber band from the last point to the pointer: blue-over-red along it {band}")
    # Shift: the click at (80, 158) lands on the 15-degree ray at its distance (11.3 degrees rounds to 15).
    run.click(*hover, shift=True)
    state = run.settled(lambda s: tool(s)["draft"] == 2, "the second point")
    p1 = tool(state)["pen"]["draft"][1]
    d = (p1[0] - p0[0], p1[1] - p0[1])
    check(on_fifteen(*d, tol=0.05) and abs(angle_of(*d) - 15.0) < 0.6, f"Shift put the point at {angle_of(*d):.2f} degrees, not on 15")
    check(abs(math.hypot(*d) - math.hypot(40.0, 8.0)) < 0.6, f"Shift changed the distance: {math.hypot(*d):.2f}")
    # Shift-drag at the third point: its arm on a 15-degree ray (a 20-degree pull rounds to 15).
    p2 = (120.0, 150.0)
    s2 = to_screen(state, *p2)
    pull = to_screen(state, p2[0] + 20.0 * math.cos(math.radians(20)), p2[1] + 20.0 * math.sin(math.radians(20)))
    # The press holds Shift too (`ui.release` lets go with the press's keys): the point goes on a ray from the second.
    run.call("ui.click", {"x": s2[0], "y": s2[1], "hold": True, "shift": True})
    for k in range(1, 11):
        run.call("ui.move", {"x": s2[0] + (pull[0] - s2[0]) * k / 10, "y": s2[1] + (pull[1] - s2[1]) * k / 10, "shift": True})
    run.call("ui.release", {"x": pull[0], "y": pull[1]})
    run.settled(lambda s: tool(s)["draft"] == 3, "the third point")
    # Q5 A: a point off the bed stays where it was put.
    off = next((p for p in ((-6.0, 150.0), (150.0, 224.0), (306.0, 150.0), (150.0, -6.0)) if in_view(state, p)), None)
    if off:
        run.click(*to_screen(state, *off))
        run.settled(lambda s: tool(s)["draft"] == 4, "a point off the bed")
    rev = run.engine.rev()
    run.key("Enter")
    state = run.settled(lambda s: tool(s)["draft"] == 0 and tool(s)["name"] == "select", "Enter stores the path and goes back to Select")
    one_step(run, rev, "the placed path")
    made = [l for l in layers() if l["source"].get("generator") == "pen" and l["id"] != path][-1]
    sub = made["source"]["params"]["subpaths"][0]
    arm = sub["anchors"][2]["out_handle"]
    check(arm and on_fifteen(*arm, tol=0.05) and abs(angle_of(*arm) - 15.0) < 0.6, f"Shift did not put the pulled arm on 15 degrees: {arm} ({angle_of(*arm or (1, 0)):.2f})")
    check(abs(angle_of(sub["anchors"][1]["x"] - p0[0], sub["anchors"][1]["y"] - p0[1]) - 15.0) < 0.6, "the stored second point is off its 15-degree ray")
    if off:
        last = sub["anchors"][3]
        check(abs(last["x"] - off[0]) < 0.6 and abs(last["y"] - off[1]) < 0.6, f"the point off the bed was moved: {last['x']:.2f}, {last['y']:.2f} (put at {off})")
    run.shot("uipen-placed")
    notes.append(f"rubber band shown; Shift: point at {angle_of(*d):.1f} deg, arm at {angle_of(*arm):.1f} deg; "
                 f"{'point off the bed kept at ' + str(off) if off else 'no off-bed point in view'}; Enter back to Select")

    # -- Q12: the knife shows what it does ----------------------------------------------------------------------------
    square = add("pen", {"subpaths": [{"anchors": [corner(200.0, 40.0), corner(260.0, 40.0), corner(260.0, 100.0), corner(200.0, 100.0)], "closed": True}]}, "UP square")
    state = run.settled(lambda s: s["pending"] == 0, "the square drawn")
    run.click(*to_screen(state, 290.0, 212.0))
    state = run.settled(lambda s: s["selected"] == [], "nothing selected")
    over(state, (150.0, 150.0))
    run.key("K")
    state = run.settled(lambda s: tool(s)["name"] == "knife", "K takes the knife")
    over(state, (200.0, 70.0))
    state = run.settled(lambda s: tool(s)["knife"]["target"] == square and tool(s)["knife"]["anchors"] == 4, "the knife shows the square's points under it")
    run.shot("uipen-knife-hover")
    over(state, (230.0, 150.0))
    run.settled(lambda s: tool(s)["knife"]["target"] is None, "off the square the knife shows no layer")
    rev = run.engine.rev()
    k0, k1 = to_screen(state, 185.0, 70.0), to_screen(state, 275.0, 64.0)
    run.call("ui.click", {"x": k0[0], "y": k0[1], "hold": True})
    for k in range(1, 13):
        run.call("ui.move", {"x": k0[0] + (k1[0] - k0[0]) * k / 12, "y": k0[1] + (k1[1] - k0[1]) * k / 12})
    state = run.settled(lambda s: tool(s)["knife"]["dragging"] and tool(s)["knife"]["crossings"] == 2, "the cut previewed while dragging")
    kn = tool(state)["knife"]
    check(kn["target"] == square and kn["pieces"] == 2, f"the preview: {kn}")
    check(run.engine.rev() == rev, "the knife stored something before the release")
    run.shot("uipen-knife-preview")
    run.call("ui.release", {"x": k1[0], "y": k1[1]})
    stepped("the release cuts the square", rev, lambda: len(params(square)["subpaths"]) == 2)
    check(all(not p["closed"] for p in params(square)["subpaths"]), "a piece of the cut square is still closed")
    state = run.settled(lambda s: not tool(s)["knife"]["dragging"], "the cut done")
    run.shot("uipen-knife-cut")
    rev = run.engine.rev()
    e0, e1 = to_screen(state, 205.0, 175.0), to_screen(state, 255.0, 190.0)
    run.drag(e0[0], e0[1], e1[0], e1[1], steps=8)
    run.settled(lambda s: "crosses no pen layer" in s["status"], "a cut across nothing says so")
    check(run.engine.rev() == rev, "a cut across nothing stored something")
    to_select()
    notes.append("knife: the square's 4 points shown under it with nothing selected; dragged from empty paper, 2 crossings and 2 pieces previewed, cut on release (one step); a cut across nothing said so")
    return "; ".join(notes)
