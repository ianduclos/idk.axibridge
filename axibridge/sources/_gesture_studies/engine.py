"""Run a resolved study to app paths (mm, frame origin).

Two engines:

- `kit` — the frozen gesture kit (`kit.run(recipe, library=...)`), inks →
  `Path`s. Closed inks are closed exactly (first == last); `filled` follows
  the kit (outline rings that occlude), only ever on a closed path.
- `hand_drift` — the first study delegates to the Hand Drift generator's own
  frozen engine (`sources/hand_drift.render_paths`), so its output is the
  standalone generator's. Hands and tempos outside that engine's frozen set
  come from the Gesture Studies library (same compact grammar format).

Both simplify at 0.01 mm (sub-visible; the Hand Drift baseline) and keep the
placement contract: ink inside the recipe frame (`_fit_inside` safety net).

Preview cancellation: the frozen kit never calls the app's `checkpoint()`;
`install_hooks()` wraps every registered kit stage and the long research
inner loops (grammar restyle, regime render) with checkpoint calls. The
wrappers only call `checkpoint()` and `report_progress()` and pass every
argument through, so output is unchanged (the parity test runs through them).

Progress (the bench status bar, docs/MODULES.md): while a `stage_progress`
plan is active, every finished kit stage is one step of the plan and a
renderer's marks (each a `regime.render` call for nib-style renderers) are
sub-steps of its step, so a slow study reports "step 3 of 8 · renderer nib ·
mark 120 of 400". The plan's total is an estimate from the recipe (arrangers
may call voices more often), so the fraction never goes backwards and stops
short of 1 until the run returns.
"""
from __future__ import annotations

import dataclasses
import functools
import json
import threading
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar

import numpy as np

from ...model import Path
from ...registry import report_progress
from ...render_work import checkpoint
from . import frozen_library as FL
from . import kit as _kit
from .kit import core as _core
from .kit._research import grammar as _grammar
from .kit._research import regime as _regime

_HOOKED = False


class _Plan:
    """Step progress of one run: `total` estimated steps mapped onto [lo, hi]."""

    def __init__(self, total: int, lo: float, hi: float, kinds, start: float | None = None) -> None:
        self.total, self.lo, self.hi, self.kinds = max(1, int(total)), lo, hi, kinds
        self.done = 0
        self.sub = [0, 0]           # marks inked / marks given, inside a renderer step
        self.paused = 0             # >0: steps are counted by an outer wrapper (synthesis growth)
        self.best = lo if start is None else start     # an outer wrapper may report below lo first

    def counts(self, kind: str) -> bool:
        return not self.paused and (self.kinds is None or kind in self.kinds)

    def report(self, msg: str) -> None:
        done = self.done + (self.sub[0] / self.sub[1] if self.sub[1] else 0.0)
        frac = self.lo + (self.hi - self.lo) * min(0.99, done / max(self.total, self.done + 1))
        self.best = max(self.best, frac)
        report_progress(self.best, msg)

    def at(self, frac: float, msg: str) -> None:
        """An outer wrapper's own fraction (never backwards)."""
        self.best = max(self.best, frac)
        report_progress(self.best, msg)

    def step_label(self, kind: str, mid: str, finished: bool = False) -> str:
        k = self.done if finished else self.done + 1
        of = f" of {self.total}" if k <= self.total else ""     # past the estimate: no false total
        return f"step {k}{of} · {kind} {mid}"


_PLAN: ContextVar["_Plan | None"] = ContextVar("gesture_studies_stage_plan", default=None)


@contextmanager
def stage_progress(total: int, lo: float = 0.05, hi: float = 0.95, kinds=None, start: float | None = None):
    """Report each kit stage (of `kinds`; None = every kind) as a step of ~`total`."""
    plan = _Plan(total, lo, hi, kinds, start)
    token = _PLAN.set(plan)
    try:
        yield plan
    finally:
        _PLAN.reset(token)


def recipe_steps(recipe: dict) -> int:
    """Estimated kit stages of a recipe: per part a voice, its modulators and a
    renderer, plus the arranger."""
    parts = recipe.get("parts") or []
    return 1 + sum(2 + len(p.get("modulators") or []) for p in parts if isinstance(p, dict))


def _stage(fn, kind: str = "stage", mid: str = ""):
    @functools.wraps(fn)
    def wrapped(*a, **k):
        checkpoint()
        plan = _PLAN.get()
        if plan is not None and plan.counts(kind):
            marks = a[1] if len(a) > 1 else k.get("marks")
            plan.sub = [0, len(marks) if kind == "renderer" and hasattr(marks, "__len__") else 0]
            plan.report(plan.step_label(kind, mid))
            try:
                out = fn(*a, **k)
            finally:
                plan.sub = [0, 0]
            plan.done += 1
            plan.report(plan.step_label(kind, mid, finished=True))
        else:
            out = fn(*a, **k)
        checkpoint()
        return out
    wrapped._gs_hooked = True
    return wrapped


def _loop(fn):
    @functools.wraps(fn)
    def wrapped(*a, **k):
        checkpoint()
        return fn(*a, **k)
    wrapped._gs_hooked = True
    return wrapped


def _ink_loop(fn):
    """`regime.render`: one mark inked. Inside a renderer step it is a sub-step."""
    @functools.wraps(fn)
    def wrapped(*a, **k):
        checkpoint()
        out = fn(*a, **k)
        plan = _PLAN.get()
        if plan is not None and plan.sub[1] and not plan.paused:
            plan.sub[0] = min(plan.sub[0] + 1, plan.sub[1])
            plan.report(f"inking mark {plan.sub[0]} of {plan.sub[1]}")
        return out
    wrapped._gs_hooked = True
    return wrapped


def install_hooks() -> None:
    global _HOOKED
    if _HOOKED:
        return
    _kit.discover()
    for kind, mods in _core._REGISTRY.items():
        for mid, m in list(mods.items()):
            if not getattr(m.fn, "_gs_hooked", False):
                mods[mid] = dataclasses.replace(m, fn=_stage(m.fn, str(kind), str(mid)))
    for mod, name, wrap in ((_grammar, "restyle", _loop), (_regime, "render", _ink_loop)):
        f = getattr(mod, name)
        if not getattr(f, "_gs_hooked", False):
            setattr(mod, name, wrap(f))
    _HOOKED = True


install_hooks()

SIMPLIFY_MM = 0.01


def _simplify(arrs: list[np.ndarray]) -> list[np.ndarray]:
    import shapely  # noqa: PLC0415
    keep = [np.asarray(a, dtype=np.float64) for a in arrs]
    idx = [i for i, a in enumerate(keep) if len(a) >= 2]
    if not idx:
        return keep
    geoms = shapely.linestrings(np.vstack([keep[i] for i in idx]),
                                indices=np.repeat(np.arange(len(idx)), [len(keep[i]) for i in idx]))
    for i, g in zip(idx, shapely.simplify(geoms, SIMPLIFY_MM, preserve_topology=False)):
        c = shapely.get_coordinates(g)
        if len(c) >= 2:
            keep[i] = c
    return keep


def inks_to_paths(inks) -> list[Path]:
    """Kit inks → Paths: simplified, closed rings closed exactly, `filled`
    only on a closed ring with ≥ 4 points."""
    return [p for _, p in _inks_to_tagged(inks)]


def ink_name(ink) -> str:
    """The Flexoki pen a kit ink names: meta "ink", else a "colour" given as a name."""
    return str(ink.meta.get("ink") or ink.meta.get("colour") or "black")


INK = "#100f0f"           # Flexoki black: an ink that names no pen


@functools.lru_cache(maxsize=1)
def _flexoki() -> dict[str, str]:
    from .studies import flexoki  # noqa: PLC0415
    return flexoki()


def ink_style(ink) -> tuple[str, float]:
    """(colour, pen width mm) an ink is drawn with, for the bench's preview:
    meta "colour" when it is a hex, else the Flexoki pen its name names."""
    c = ink.meta.get("colour")
    if isinstance(c, str) and c.startswith("#"):
        colour = c
    else:
        colour = _flexoki().get(ink_name(ink), INK)
    return colour, float(ink.pen)


def _tagged(inks, tag=None) -> list[tuple[int, Path, object]]:
    """(part index — or tag(ink) — , Path, ink) per kept ink (see inks_to_paths)."""
    arrs = _simplify([ink.points for ink in inks])
    out = []
    for ink, a, full in zip(inks, arrs, (ink.points for ink in inks)):
        if len(a) < 2:
            continue
        part = int(ink.meta.get("part", 0)) if tag is None else tag(ink)
        if ink.closed:
            ring = a if len(a) >= 4 else np.asarray(full, dtype=np.float64)
            pts = [(float(x), float(y)) for x, y in ring]
            if pts[0] != pts[-1]:
                pts.append(pts[0])
            pts[-1] = pts[0]
            out.append((part, Path(points=pts, filled=bool(ink.filled) and len(pts) >= 4), ink))
        else:
            out.append((part, Path(points=[(float(x), float(y)) for x, y in a], filled=False), ink))
    return out


def _inks_to_tagged(inks, tag=None) -> list[tuple[int, Path]]:
    """(part index — or tag(ink) — , Path) per kept ink (see inks_to_paths)."""
    return [(part, p) for part, p, _ in _tagged(inks, tag)]


# ---------------------------------------------------------------------------
# measurement roles: a study whose recipe draws its own measurement beside the
# drawing (Specimen plate, Dance atlas, Drawing and its measure, …) keeps each
# kind of measurement on its own layer. Read from the frozen kit's ink meta,
# never by editing the kit.
# ---------------------------------------------------------------------------

DRAWING = "drawing"
#: measurement role → its layer's label ("Measure · Chart", …), in stack order
ROLE_LABELS = {"chart": "Chart", "index": "Numbers", "answer": "Answer", "shadow": "Shadow", "rechain": "Re-chain"}


def role_of(ink) -> str | None:
    """The kind of measurement a kit ink draws, or None for the drawing.

    `measure_wire` (kit/measure_pairs.py) writes meta "measure_role"; other
    renderers keep only the mark's voice id, which measure_pairs /
    measure_next give as "measure:<role>"; the `annotate` modulator's chart
    (kit/voices_machine_diagram.py, Drawing and its measure) has voice id
    "annotate". A role the app does not know draws with the drawing."""
    role = ink.meta.get("measure_role")
    if role in ROLE_LABELS:
        return role
    voice = str(ink.meta.get("voice") or "")
    if voice.startswith("measure:") and voice[8:] in ROLE_LABELS:
        return voice[8:]
    if voice == "annotate":
        return "chart"
    return None


def _role_keeps(ink, want: str | None) -> bool:
    """Does an ink belong to the selected role (None = the whole sheet)?"""
    if want is None:
        return True
    return role_of(ink) == (None if want == DRAWING else want)


def sheet_roles(engine: str, recipe: dict, lib: FL.FrozenLibrary) -> list[str]:
    """What the finished drawing (no devices) holds: DRAWING when it has
    unmeasured ink, then each measurement role it draws, in ROLE_LABELS order."""
    if engine == "hand_drift":
        return [DRAWING]
    have = {role_of(k) for k in run_kit(recipe, lib).inks if len(k.points) >= 2}
    return ([DRAWING] if None in have else []) + [r for r in ROLE_LABELS if r in have]


def split_roles(roles: list[str]) -> list[str]:
    """The measurement roles kept as their own layers: all of them when the
    sheet holds at least two kinds of ink (drawing + a measurement, or two
    measurements), none when one layer would hold everything anyway."""
    return [r for r in roles if r != DRAWING] if len(roles) >= 2 else []


# The last few sheets, by recipe + library: the layers of one chorus resolve
# the same recipe and each keeps its own voice, so they share one run.
_SHEETS: "OrderedDict[str, object]" = OrderedDict()
_SHEETS_MAX = 4
_SHEETS_LOCK = threading.Lock()


def _sheet_key(recipe: dict, lib: FL.FrozenLibrary) -> str:
    pins = sorted(f"{k}/{i}@{h}" for (k, i), h in lib.pins.items())
    return json.dumps([recipe, str(FL.ROOT), lib.snapshot_id, pins], sort_keys=True, separators=(",", ":"))


def run_kit(recipe: dict, lib: FL.FrozenLibrary):
    key = _sheet_key(recipe, lib)
    with _SHEETS_LOCK:
        hit = _SHEETS.get(key)
        if hit is not None:
            _SHEETS.move_to_end(key)
            return hit
    report_progress(0.05, "drawing the study")
    with stage_progress(recipe_steps(recipe), 0.05, 0.95):
        sheet = _kit.run(recipe, library=lib)
    report_progress(0.95, f"{len(sheet.inks)} ink paths")
    with _SHEETS_LOCK:
        _SHEETS[key] = sheet
        while len(_SHEETS) > _SHEETS_MAX:
            _SHEETS.popitem(last=False)
    return sheet


def _fit_inside(paths: list[Path], width: float, height: float) -> list[Path]:
    from ..hand_drift import _fit_inside as fit  # noqa: PLC0415 — one implementation of the contract
    return fit(paths, width, height)


def frame_of(engine: str, recipe: dict) -> tuple[float, float]:
    if engine == "hand_drift":
        return float(recipe["width"]), float(recipe["height"])
    return float(recipe["frame"][0]), float(recipe["frame"][1])


# ---------------------------------------------------------------------------
# Hand Drift engine with library hands
# ---------------------------------------------------------------------------

def _hd_grammar(lib: FL.FrozenLibrary, name: str):
    """A library hand in the Hand Drift engine's compact grammar form."""
    from .._hand_drift.grammar import Grammar  # noqa: PLC0415
    e = lib.entry("hand", name)
    lib.check(e, "generate")
    key = ("hd-grammar", name, lib.hash_of("hand", name))
    with FL._LOAD_LOCK:
        if key in FL._LOADED:
            return FL._LOADED[key]
    folder = lib.folder("hand", name)
    g = _kit.library.decode_hand_json(_kit.library.read_npz(folder / e["files"]["tables"]),
                                      _kit.library.read_json_gz(folder / e["files"]["sheet"]))
    kp = {k: [] for k in ("line", "arc", "clothoid", "corner")}
    for toks in g["strokes"]:
        for t in toks:
            kp[t[0]].append(list(t[1:]))
    gram = Grammar(name, g["trans"], g["stroke_lengths"], dict(g["scale"]), dict(g["spread"]), kp).warm()
    with FL._LOAD_LOCK:
        return FL._LOADED.setdefault(key, gram)


def _hd_timing(lib: FL.FrozenLibrary, name: str) -> dict:
    tm = lib.load("tempo", name)
    t = np.asarray(tm.t, dtype=np.float64)
    fps = float(getattr(tm, "fps", 0.0) or (1.0 / float(np.median(np.diff(t)))))
    out = {"t": t, "speed": np.asarray(tm.speed, np.float64), "phi": np.asarray(tm.phi, np.float64),
           "jitter": np.asarray(tm.jitter, np.float64), "fps": fps, "label": getattr(tm, "label", name)}
    return out


def run_hand_drift(recipe: dict, lib: FL.FrozenLibrary) -> list[Path]:
    from .. import hand_drift as hd  # noqa: PLC0415
    from .._hand_drift import hands as H  # noqa: PLC0415
    names = {k: recipe[k] for k in ("hand_1", "hand_2", "hand_3", "hand_4", "timing")}
    loose = {**recipe, "hand_1": "matisse", "hand_2": "matisse", "hand_3": "none", "hand_4": "none",
             "timing": "staccato"}
    params = hd.HandDriftParams(**loose).model_copy(update=names)

    def load_hand(name: str):
        return H.load_hand(name) if name in H.HAND_IDS else _hd_grammar(lib, name)

    def load_timing(name: str):
        return H.load_timing(name) if name in H.TIMING_IDS else _hd_timing(lib, name)

    return hd.render_paths(params, load_hand=load_hand, load_timing=load_timing)


def render_voices(recipe: dict, lib: FL.FrozenLibrary, inks: list[str] | None = None) -> dict[int, list[Path]]:
    """A kit recipe → its paths per part (voice), or per ink name when `inks`
    names the voices (index in `inks`), fitted inside the frame as ONE drawing
    (so voices kept as separate layers stay in register)."""
    return {k: [p for p, _ in v] for k, v in render_voices_styled(recipe, lib, inks).items()}


def render_voices_styled(recipe: dict, lib: FL.FrozenLibrary, inks: list[str] | None = None, *,
                         measure_role: str | None = None) -> dict[int, list[tuple[Path, tuple[str, float]]]]:
    """render_voices with each path's (colour, pen width) — what the bench draws it in.
    `measure_role` keeps one kind of ink (DRAWING or a measurement role) after
    the whole sheet is fitted, so the parts stay in register."""
    W, H = frame_of("kit", recipe)
    tag = None
    if inks:
        def tag(ink):
            name = ink_name(ink)
            if name not in inks:
                raise ValueError(f"the drawing uses the pen {name!r}, which is not one of this study's inks {inks}")
            return inks.index(name)
    tagged = _tagged(run_kit(recipe, lib).inks, tag)
    fitted = _fit_inside([p for _, p, _ in tagged], W, H)
    out: dict[int, list[tuple[Path, tuple[str, float]]]] = {}
    for (part, _, ink), p in zip(tagged, fitted):
        if _role_keeps(ink, measure_role):
            out.setdefault(part, []).append((p, ink_style(ink)))
    return out


# ---------------------------------------------------------------------------
# measuring devices (study bench v3, move G): laid on the finished sheet
# ---------------------------------------------------------------------------

MEASURE = "measure"       # the tag of a device ink (every other ink is tagged by part / voice)
_MEASURED: "OrderedDict[str, tuple]" = OrderedDict()
_MEASURED_MAX = 4


def drawing_sheet(engine: str, recipe: dict, lib: FL.FrozenLibrary):
    """The finished drawing as a kit Sheet. Kit: its run. Hand Drift: its paths
    as marks + inks in drawing order (one part), so the devices that read the
    pen's order and the finished ink have them; it records no score or clock."""
    if engine != "hand_drift":
        return run_kit(recipe, lib)
    paths = run_hand_drift(recipe, lib)
    pen = float(recipe["pen"])
    marks, inks = [], []
    for i, p in enumerate(paths):
        pts = np.asarray(p.points, dtype=np.float64)
        marks.append(_core.Mark(pts, {}, {"part": 0, "voice": "hand_drift"}))
        inks.append(_core.Ink(pts, closed=len(pts) >= 4 and bool(np.allclose(pts[0], pts[-1])),
                              filled=bool(p.filled), pen=pen, meta={"part": 0, "hd": i}))
    W, H = frame_of(engine, recipe)
    return _core.Sheet((W, H), marks, inks, {"recipe": {"seed": int(recipe["seed"]), "frame": [W, H]},
                                             "library": [], "notes": {}})


def measured_sheet(engine: str, recipe: dict, lib: FL.FrozenLibrary, devices: list[dict]):
    """(sheet with the devices laid on it, a note per device); the last few kept."""
    from . import devices as D  # noqa: PLC0415
    key = json.dumps([engine, _sheet_key(recipe, lib), devices], sort_keys=True, separators=(",", ":"))
    with _SHEETS_LOCK:
        hit = _MEASURED.get(key)
        if hit is not None:
            _MEASURED.move_to_end(key)
            return hit
    base = drawing_sheet(engine, recipe, lib)
    report_progress(0.96, "measuring")
    out = D.apply(base, devices, lib, memo_key=json.dumps([engine, _sheet_key(recipe, lib)]))
    with _SHEETS_LOCK:
        _MEASURED[key] = out
        while len(_MEASURED) > _MEASURED_MAX:
            _MEASURED.popitem(last=False)
    return out


def render_measured(engine: str, recipe: dict, lib: FL.FrozenLibrary, devices: list[dict],
                    inks: list[str] | None = None, *, measure_device: str | None = None,
                    measure_role: str | None = None):
    """A study with devices → ((W, H) grown by any `beside` panel,
    [(tag, Path, (colour, width))] in pen order, the device notes). The tag is
    MEASURE for a device ink, else the part (or, with `inks`, the voice index).
    Drawing and devices are fitted inside the frame as ONE drawing, so the
    drawing and its Measure layer stay in register; Hand Drift's own paths are
    used as they are (not simplified twice). A selected device is filtered
    AFTER fitting the whole sheet, preserving every panel's position."""
    sheet, notes = measured_sheet(engine, recipe, lib, devices)
    W, H = sheet.frame

    def tag(ink):
        if ink.meta.get("layer") == "device":
            return MEASURE
        if inks:
            name = ink_name(ink)
            if name not in inks:
                raise ValueError(f"the drawing uses the pen {name!r}, which is not one of this study's inks {inks}")
            return inks.index(name)
        return int(ink.meta.get("part", 0))

    if engine == "hand_drift":
        hd = run_hand_drift(recipe, lib)
        pen = float(recipe["pen"])
        dev = _tagged([k for k in sheet.inks if k.meta.get("layer") == "device"], tag)
        it = iter(dev)
        tagged = []
        for k in sheet.inks:
            if k.meta.get("layer") == "device":
                nxt = next((t for t in it if t[2] is k), None)
                if nxt is not None:
                    tagged.append(nxt)
            else:
                tagged.append((0, hd[int(k.meta["hd"])], k))
        styles = [ink_style(k) if t == MEASURE else (INK, pen) for t, _, k in tagged]
    else:
        tagged = _tagged(sheet.inks, tag)
        styles = [ink_style(k) for _, _, k in tagged]
    fitted = _fit_inside([p for _, p, _ in tagged], W, H)
    return (float(W), float(H)), [
        (t, p, s) for (t, _, ink), p, s in zip(tagged, fitted, styles)
        if ((measure_device is None or ink.meta.get("device") == measure_device) if t == MEASURE
            else _role_keeps(ink, measure_role))
    ], notes


def render(engine: str, recipe: dict, lib: FL.FrozenLibrary) -> list[Path]:
    """A resolved, validated recipe → app paths inside its frame."""
    return render_styled(engine, recipe, lib)[0]


def render_styled(engine: str, recipe: dict, lib: FL.FrozenLibrary, *,
                  measure_role: str | None = None) -> tuple[list[Path], list[tuple[str, float]]]:
    """render() and each path's (colour, pen width): the bench draws every ink
    in its pen colour at its width (bench v3). The paths are render()'s exactly
    (`measure_role`: only that kind of ink, filtered after fitting the sheet)."""
    if engine == "hand_drift":
        if measure_role not in (None, DRAWING):
            return [], []
        paths = run_hand_drift(recipe, lib)
        return paths, [(INK, float(recipe["pen"]))] * len(paths)
    W, H = frame_of(engine, recipe)
    tagged = _tagged(run_kit(recipe, lib).inks)
    fitted = _fit_inside([p for _, p, _ in tagged], W, H)
    keep = [(p, ink_style(ink)) for (_, _, ink), p in zip(tagged, fitted) if _role_keeps(ink, measure_role)]
    return [p for p, _ in keep], [s for _, s in keep]
