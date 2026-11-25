"""Steps 1b and 14ze of check.py (document mode): the ways in (Ian, 2026-11-24: "not clear about opening a specific type
of layer or the generator gallery. when i open the bench window i cant change the bench").

- 1b, before any bench was opened this session: the title bar's Bench with no generator layer selected opens the
  catalogue narrowed to generators ("Open a Bench"), and the generator picked there opens its bench, adding nothing.
- 14ze: an empty document says where layers come from (Layers and the Inspector); the Layers footer's New layer
  menu makes a Pen, a Freehand and a Shape layer (each one step, its tool taken) and opens the catalogue and the
  Gallery; the bench's picker switches the takeover to another generator in place (the try row and the title follow),
  keeps the tries of the bench left for the session, and from a bench reopened from a kept layer abandons that edit
  without asking (the layer is unchanged); the title bar's Bench goes back to the last generator benched.

Kept apart from check.py so branches that each add a step merge without touching each other's code; `check.py`
imports it lazily.
"""

import time


def lib(state):
    return state["library"]["modules"]


def lay(state):
    return state.get("layout") or {}


def wb(state):
    return state.get("workbench") or {}


def menu_text(state, words):
    """`words` in an open popup (a menu or a select's list): a text off the window's own layers."""
    found = [t for t in state["texts"] if t["text"] == words and t["layer"] not in ("Background", "Middle")]
    return found[-1] if found else None


MENU_WORDS = ("Pen", "Freehand", "Shape", "Generator…", "Gallery…")


def menu_rows_near(state, button):
    """The New layer menu's rows still painted around its button (the menu hangs from it)."""
    return [t for t in state["texts"] if t["text"] in MENU_WORDS and t["layer"] not in ("Background", "Middle")
            and abs(t["x"] - button["x"]) < 220 and t["y"] > button["y"] - 260]


def new_layer_menu(g, run, words):
    """Opens the Layers footer's New layer menu and picks `words` from it."""
    button = g["CATALOGUE_BUTTON"]
    state = run.settled(lambda s: [t for t in s["texts"] if t["text"] == button], "the New layer button")
    at = [t for t in state["texts"] if t["text"] == button][0]
    run.click(*g["centre"](at))
    state = run.settled(lambda s: menu_text(s, words) is not None, f"`{words}` in the New layer menu")
    run.click(*g["centre"](menu_text(state, words)))
    # The menu closes over a few passes and its rows are still painted meanwhile, the first (`Pen`) last, over the
    # button (it would be taken for the catalogue's Pen row): wait until none is left near the button.
    run.settled(lambda s: not menu_rows_near(s, at), "the New layer menu gone")


def drawn_and_still(state):
    """The bench's current try has its drawing and nothing is being drawn."""
    w = wb(state)
    drawn = w.get("drawn") or []
    return w and not w.get("waiting") and 0 <= w.get("current", -1) < len(drawn) and drawn[w["current"]]


def pick_generator(g, run, label):
    """The bench's picker (the generator's name at the top of its column) opened, the start of `label` typed into its
    search field (focused as the list opens) and `label` picked from what is left."""
    state = run.settled(lambda s: g["bench_control"](s, "picker"), "the bench's picker")
    run.click(*g["bench_control"](state, "picker"))
    run.settled(lambda s: menu_text(s, "Procedural") is not None or menu_text(s, "Starred") is not None, "the picker's list open")
    # Lower case and cut short, so the typed text is never taken for the entry.
    run.call("ui.type", {"text": label.lower()[:6]})
    state = run.settled(lambda s: menu_text(s, label) is not None, f"`{label}` in the picker's narrowed list")
    run.click(*g["centre"](menu_text(state, label)))


def title_has(state, words):
    """A text of the title bar (above the options bar) that contains `words`."""
    top = g_panel(state, "Options")[1]
    return [t for t in state["texts"] if words in t["text"] and t["y"] + t["h"] <= top + 1]


g_panel = None


def step_entry_first(run, g):
    """Before any bench this session, the title bar's Bench with nothing selected: the catalogue as Open a Bench
    (generators only, no drawn kinds), and Enter on a generator opens its bench without adding a layer."""
    global g_panel
    g_panel = g["panel_rect"]
    check, centre = g["check"], g["centre"]
    state = run.inspect()
    check(lay(state).get("bench_last") is None and not lay(state).get("benches_parked"), f"a bench was used before step 1b: {lay(state)}")
    selected = list(state["selected"])
    g["canvas_click"](run, g["empty_point"](run))
    state = run.settled(lambda s: s["selected"] == [], "empty paper clears the selection")
    layers_before = [l["id"] for l in run.engine.project()["layers"]]
    run.click(*centre(g["title_word"](state, "Bench")))
    state = run.settled(lambda s: lib(s)["open"] and lib(s).get("for_bench") and g["in_dialog"](s, "Open a Bench") and lib(s)["rows"],
                        "the title bar's Bench with no bench used: the catalogue as Open a Bench")
    ids = [r["id"] for r in lib(state)["rows"]]
    check(not [i for i in ids if i.startswith("draw:") or i in ("pen", "drawing", "shape", "brush")], f"the drawn kinds are in Open a Bench: {ids}")
    check(not wb(state) and lay(state).get("place") == "Compose", f"a bench opened by itself: {lay(state).get('place')}")
    check(g["in_dialog"](state, "Open in Bench"), "the catalogue's main button does not say Open in Bench")
    run.shot("entry-bench-catalogue")
    run.call("ui.type", {"text": "territory"})
    run.settled(lambda s: lib(s)["rows"] and lib(s)["rows"][0]["id"] == "territory", "Territory first after typing")
    run.key("Enter")
    state = run.settled(lambda s: wb(s).get("module") == "territory" and lay(s).get("place") == "Bench" and not lib(s)["open"], "Enter opens Territory's bench", 60)
    g["bench_ready"](run, "Territory from Open a Bench")
    check([l["id"] for l in run.engine.project()["layers"]] == layers_before, "Open a Bench added a layer")
    check(not wb(state).get("reopened"), "the bench says it was reopened from a layer")
    run.shot("entry-bench-from-catalogue")
    g["bench_click"](run, "Close")
    state = run.settled(lambda s: not wb(s) and lay(s).get("place") == "Compose" and lay(s).get("bench_last") == "territory"
                        and lay(s).get("benches_parked") == ["territory"], "the bench closed and kept for the session")
    # Back to where step 1 left the walk: its layer selected.
    if selected:
        name = next(l["name"] for l in run.engine.project()["layers"] if l["id"] == selected[-1])
        g["select_layer"](run, name)
        run.settled(lambda s: s["selected"] == selected, "the walk's selection back")
    return "Bench with no bench used and nothing selected opened Open a Bench (generators only); Enter on Territory opened its bench, no layer added; Close kept it"


def step_entry(run, g):
    global g_panel
    g_panel = g["panel_rect"]
    check, centre, wait = g["check"], g["centre"], g["wait"]
    notes = []
    labels = g["module_labels"](run)[1]

    # -- the empty document: Layers and the Inspector say where layers come from -------------------------------------
    run.call("doc.new", {"recovery_action": "discard"})
    run.settled(lambda s: not run.engine.project()["layers"], "a new, empty document")
    run.call("app.command", {"id": "axibridge.tool_select"})
    hint = "No layers yet: New layer, below, adds one"
    state = run.settled(lambda s: [t for t in g["panel_texts"](s, "Layers") if t["text"] == hint], "the empty Layers list's hint")
    # One quiet line at the panel's top, as the Layers list's (no second heading, rule and icon over it).
    check([t for t in g["panel_texts"](state, "Inspector") if t["text"] == "No layers yet: New layer, under Layers, adds one"], "the empty Inspector does not point at New layer")
    button = [t for t in g["panel_texts"](state, "Layers") if t["text"] == g["CATALOGUE_BUTTON"]]
    check(button, "no New layer button in the Layers footer")
    hint_t = [t for t in g["panel_texts"](state, "Layers") if t["text"] == hint][0]
    check(hint_t["y"] < button[0]["y"] - 100, f"the hint is not at the list's top: {hint_t} vs {button[0]}")
    run.shot("entry-empty-document")
    notes.append("empty: Layers and the Inspector point at New layer")

    # -- the New layer menu ------------------------------------------------------------------------------------------
    run.click(*centre(button[0]))
    state = run.settled(lambda s: all(menu_text(s, w) for w in ("Pen", "Freehand", "Shape", "Generator…", "Gallery…")), "the New layer menu's five entries")
    ys = [menu_text(state, w)["y"] for w in ("Pen", "Freehand", "Shape", "Generator…", "Gallery…")]
    check(ys == sorted(ys), f"the menu's order is not Pen, Freehand, Shape, Generator…, Gallery…: {ys}")
    run.shot("entry-new-layer-menu")
    run.key("Escape")
    run.settled(lambda s: menu_text(s, "Generator…") is None, "Escape closes the menu")
    for label, module, tool in (("Pen", "pen", "pen"), ("Freehand", "drawing", "draw"), ("Shape", "shape", "shape")):
        before = {l["id"] for l in run.engine.project()["layers"]}
        rev = run.engine.rev()
        new_layer_menu(g, run, label)
        added = wait(f"the {label} layer", lambda: [l for l in run.engine.project()["layers"] if l["id"] not in before], timeout=15)
        check(len(added) == 1 and added[0]["source"].get("generator") == module, f"New layer > {label} made {added}")
        g["one_step"](run, rev, f"New layer > {label}")
        run.settled(lambda s: s["selected"] == [added[0]["id"]] and g["pen_of"](s)["name"] == tool, f"the {label} layer selected, the {tool} tool taken")
        if label == "Pen":
            run.shot("entry-new-pen-layer")
        run.key("V")
        run.key("Z", command=True)
        wait(f"the {label} layer undone", lambda: added[0]["id"] not in {l["id"] for l in run.engine.project()["layers"]}, timeout=10)
    notes.append("New layer > Pen, Freehand, Shape: one step each, the tool taken")
    new_layer_menu(g, run, "Generator…")
    state = run.settled(lambda s: lib(s)["open"] and lib(s)["as_new_layer"] and not lib(s).get("for_bench") and g["in_dialog"](s, "New Layer") and lib(s)["rows"],
                        "New layer > Generator… opens the catalogue as New Layer")
    ids = [r["id"] for r in lib(state)["rows"]]
    check(ids[:3] == ["draw:pen", "draw:freehand", "draw:shape"], f"the catalogue's drawn kinds are not first: {ids[:5]}")
    run.shot("entry-generator-catalogue")
    run.click(*centre(g["dialog_button"](state, "Close")))
    run.settled(lambda s: not lib(s)["open"], "the catalogue closed")
    new_layer_menu(g, run, "Gallery…")
    state = run.settled(lambda s: s["library"]["gallery"]["open"], "New layer > Gallery… opens the Gallery")
    run.shot("entry-gallery")
    run.key("Escape")
    state = run.settled(lambda s: True, "a pass")
    if state["library"]["gallery"]["open"]:
        run.click(*centre(g["dialog_button"](state, "Close")))
    run.settled(lambda s: not s["library"]["gallery"]["open"], "the Gallery closed")
    check(not run.engine.project()["layers"], "the menu's walk left layers behind")
    notes.append("Generator… opened New Layer, Gallery… the Gallery")

    # -- the bench's picker: a kept layer's bench abandoned without asking, tries kept per generator --------------------
    run.call("doc.apply", {"op": "add_generator_layer", "module": "polygon", "params": {"radius": 30, "sides": 6}})
    polygon = run.engine.project()["layers"][-1]["id"]
    name = run.engine.project()["layers"][-1]["name"]
    run.click(*centre(g["row_of"](run.settled(lambda s: g["find"](s, "Layers", name), "the polygon listed"), "Layers", name)))
    run.settled(lambda s: s["selected"] == [polygon], "the polygon selected")
    rev = run.engine.rev()
    state = run.inspect()
    run.click(*centre(g["title_word"](state, "Bench")))
    state = run.settled(lambda s: wb(s).get("module") == "polygon" and wb(s).get("reopened") and lay(s).get("place") == "Bench", "Bench on a kept polygon reopens it, one click", 60)
    state = run.settled(lambda s: g["bench_control"](s, "picker") and drawn_and_still(s), "the reopened bench drawn, its picker shown", 60)
    pick_generator(g, run, labels["territory"])
    # The title bar is drawn before the bench in a pass: it follows one pass after the switch.
    state = run.settled(lambda s: wb(s).get("module") == "territory" and not wb(s).get("reopened") and drawn_and_still(s) and title_has(s, "Territory bench"),
                        "the picker switched to Territory in place, the title following", 60)
    check("unchanged" in (wb(state).get("note") or ""), f"the bench does not say the kept layer's edit was left: {wb(state).get('note')}")
    run.shot("entry-bench-left-reopened")
    check(run.engine.rev() == rev, "leaving a reopened bench by the picker changed the document")
    check(g["find"](state, "Layers", "Territory (try)") is not None, "the try row does not follow the picker")
    notes.append("a reopened polygon left by the picker: nothing asked, the layer unchanged")
    # A jump makes a new try; the tries and the seed are what coming back shows.
    g["bench_click"](run, "Surprise")
    state = run.settled(lambda s: drawn_and_still(s) and wb(s).get("tries", 0) >= 2, "Surprise drew a new try", 60)
    tries, seed = wb(state)["tries"], wb(state)["seed"]
    run.shot("entry-bench-picker")
    # The list, open: starred first when any, then the catalogue's groups.
    run.click(*g["bench_control"](state, "picker"))
    state = run.settled(lambda s: menu_text(s, "Procedural") is not None, "the picker's list with its groups")
    run.shot("entry-bench-picker-open")
    run.key("Escape")
    run.settled(lambda s: menu_text(s, "Procedural") is None, "the picker's list closed")
    other = labels["grid"]
    pick_generator(g, run, other)
    state = run.settled(lambda s: wb(s).get("module") == "grid" and drawn_and_still(s) and g["find"](s, "Layers", f"{other} (try)") is not None
                        and title_has(s, f"{other} bench"),
                        f"the picker switched to {other}, the try row following", 60)
    check("territory" in lay(state).get("benches_parked", []), f"Territory's bench was not kept: {lay(state)}")
    run.shot("entry-bench-switched")
    pick_generator(g, run, labels["territory"])
    state = run.settled(lambda s: wb(s).get("module") == "territory" and drawn_and_still(s), "back to Territory by the picker", 60)
    check(wb(state)["tries"] == tries and wb(state)["seed"] == seed, f"Territory's tries not kept: {wb(state)['tries']} tries seed {wb(state)['seed']}, left {tries} seed {seed}")
    notes.append(f"picker: Territory -> {other} -> Territory, its {tries} tries and seed {seed} kept")

    # -- the title bar's Bench with nothing benched selected: the last generator, with its tries ------------------------
    g["bench_click"](run, "Close")
    state = run.settled(lambda s: not wb(s) and lay(s).get("place") == "Compose", "the bench closed")
    g["canvas_click"](run, g["empty_point"](run))
    state = run.settled(lambda s: s["selected"] == [], "empty paper clears the selection")
    run.click(*centre(g["title_word"](state, "Bench")))
    state = run.settled(lambda s: wb(s).get("module") == "territory" and drawn_and_still(s) and not lib(s)["open"], "Bench goes back to the last generator benched", 60)
    check(wb(state)["tries"] == tries and wb(state)["seed"] == seed, f"the last bench came back without its tries: {wb(state)['tries']} seed {wb(state)['seed']}")
    run.shot("entry-bench-last")
    g["bench_click"](run, "Close")
    run.settled(lambda s: not wb(s) and lay(s).get("place") == "Compose", "the bench closed again")
    notes.append("title bar Bench with nothing benched selected: the last generator, its tries kept")
    return "; ".join(notes)
