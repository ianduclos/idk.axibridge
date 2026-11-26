"""Module registry: the extension mechanism for geometry modules.

Geometry module kinds (execution backends are the remaining extension point
and live in :mod:`axibridge.backends` because their lifecycle — port
ownership, threading — is nothing like a pure function over geometry):

* **Source** — ``params -> PathDocument``. Produces geometry from nothing.
  A generated document enters the compositor as a layer.
* **Effect** — ``(list[Path], params, ctx) -> list[Path]``. One step of a
  layer's non-destructive effect stack. Effects receive geometry already
  *placed* on the paper (the layer transform is applied first), so a
  physical parameter like "0.5 mm jitter" means 0.5 mm on the final sheet
  regardless of layer scale. ``ctx`` carries the layer id and translation
  for seed-stability and layer-anchored noise sampling.
* **Transform** — ``(PathDocument, params) -> PathDocument``. v1's
  document-level operation, retained for the plot-pass optimisation step
  (linesort/linemerge/simplify over resolved geometry); no longer a
  user-arranged pipeline.

Each module declares a Pydantic ``Params`` model. Its JSON Schema is shipped
to the frontend, which auto-generates the controls — adding a module requires
zero frontend work.

Registration is decorator-based::

    @register_source
    class Lissajous(SourceModule):
        id = "lissajous"
        ...

Modules placed in ``axibridge/sources/`` or ``axibridge/transforms/`` are
auto-imported at startup (see ``load_builtin_modules``), so dropping a new
file in is enough.
"""

from __future__ import annotations

import importlib
import math
import pkgutil
from abc import ABC, abstractmethod
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Callable, Iterator, Literal

from pydantic import BaseModel, Field
from pydantic_core import PydanticUndefined

from .render_work import checkpoint
from .model import Path, PathDocument


def field_bounds(field: Any) -> tuple[float, float] | None:
    """A numeric field's ``ge``/``le``, or None unless BOTH are set.

    Pydantic v2 keeps these in ``field.metadata`` as ``annotated_types``
    markers rather than as attributes on the field itself."""
    lo = hi = None
    for meta in field.metadata:
        lo = getattr(meta, "ge", lo) if getattr(meta, "ge", None) is not None else lo
        hi = getattr(meta, "le", hi) if getattr(meta, "le", None) is not None else hi
    return (float(lo), float(hi)) if lo is not None and hi is not None else None


class ModuleParams(BaseModel):
    """Base class for module parameter models (plain pydantic is fine too)."""


# -- generation progress -------------------------------------------------------
#
# Slow generators call ``report_progress`` from inside ``generate``; it is a
# no-op unless the caller (the API layer, which owns the event bus) installed
# a sink with ``progress_scope``. A contextvar so concurrent generations from
# two clients can't cross-talk; it survives FastAPI's threadpool because
# anyio copies the context into the worker thread.

_progress: ContextVar[Callable[[float, str], None] | None] = ContextVar(
    "generation_progress", default=None
)


def report_progress(frac: float | None, msg: str = "") -> None:
    """Cheap to call in inner loops: a sink decides throttling, not the module.
    ``frac`` None: a stage message whose share of the whole is unknown (the
    bench status bar stays indeterminate and shows the message)."""
    checkpoint()
    cb = _progress.get()
    if cb is not None:
        cb(frac, msg)


@contextmanager
def progress_scope(sink: Callable[[float, str], None]) -> Iterator[None]:
    token = _progress.set(sink)
    try:
        yield
    finally:
        _progress.reset(token)


class SourceModule(ABC):
    """Produces geometry from parameters alone."""

    id: str
    label: str
    description: str = ""
    Params: type[BaseModel] = ModuleParams

    def placement_frame(self, params: dict) -> tuple[float, float] | None:
        """Optional physical frame fitted uniformly when placed on the bed.

        Opt in only when the source guarantees its document lies inside this
        frame. The stored layer affine owns orientation and scale; generation
        and capture coordinates remain independent of the canvas view.
        """
        return None

    #: How this generator's output relates to the sheet's orientation.
    #: **Every source must state this** — `tests/test_orientation.py` fails on
    #: a module that leaves it ``None``, which is the regression guard the
    #: three previous orientation rounds lacked (ROADMAP "URGENT", option B).
    #: In portrait the canvas draws through `translate(H 0) rotate(90)`, so
    #: machine-frame geometry arrives a quarter-turn round unless something
    #: corrects it. Who corrects it is what this declares:
    #:
    #: ``"none"``      output has no dominant axis (a polygon, a lissajous, a
    #:                 mark the user drew themselves) — nothing to correct.
    #: ``"param"``     output is oriented AND the module exposes a rotation
    #:                 param tagged `viewRotate`/`viewAngle`/`viewOrient`, so
    #:                 `static/js/viewmap.js` remaps its default at form-render
    #:                 time. The layer must NOT also rotate, or it corrects
    #:                 twice.
    #: ``"geometry"``  output is oriented and there is no such param (a text
    #:                 baseline, a width×height field): `Session`'s placement
    #:                 transform carries portrait's quarter-turn, once, at
    #:                 layer creation.
    orientation: Literal["none", "param", "geometry"] | None = None

    #: Determinism escape hatch: ``gencache.generate_cached`` skips the memo
    #: entirely when this is False. Every built-in source is pure (same
    #: params -> same geometry) so the default is True; a future source that
    #: samples real-world state (e.g. sensor data) would flip it.
    cacheable: bool = True

    #: The param that is this generator's TIME axis, if it has one — the field
    #: the master timeline scrubs and the process popup plays. ``None`` means
    #: an instantaneous generator, which is most of them.
    #:
    #: The axis MUST be a bounded numeric field: the fold normalises against
    #: its own ``ge``/``le``, so an unbounded one is ignored rather than
    #: guessed at. Modules that already have a ``frame`` field need not
    #: declare anything — see ``effective_time_axis``.
    time_axis: str | None = None
    #: Optional UI bench declaration.  This is independent of ``time_axis``:
    #: an adapter may edit something other than a temporal process.  Catalogue
    #: output validates and copies it before exposing it to the frontend.
    bench: dict[str, Any] | None = None
    bench_capabilities: tuple[str, ...] = ()

    #: True for a source whose output depends on the project's bed (the
    #: hand-drawn ones clamp their input to it and report it as their size).
    #: Such a source declares hidden ``bed_width``/``bed_height`` params
    #: (:func:`bed_field`); :func:`with_bed` writes the project's bed into
    #: them at generate time — never into the stored params — so the memo key
    #: carries the bed and a stored layer stays exactly what was saved.
    uses_bed: bool = False

    @abstractmethod
    def generate(self, params: BaseModel) -> PathDocument:
        """Build and return a new document. Must not mutate shared state."""


#: the default bed of a source that is told none (compose.BED_WIDTH/HEIGHT;
#: repeated here because registry must not import compose)
DEFAULT_BED = (300.0, 218.0)


def bed_field(axis: str) -> Any:
    """A hidden ``bed_width``/``bed_height`` param (mm) for a ``uses_bed``
    source: the default bed unless :func:`with_bed` fills it in."""
    i = 0 if axis == "width" else 1
    return Field(default=DEFAULT_BED[i], ge=10.0, le=1200.0, title=f"Bed {axis} (mm)",
                 description="The project's bed, filled in at generate time",
                 json_schema_extra={"hidden": True})


def with_bed(src: Any, params: dict[str, Any],
             bed: tuple[float, float] | None) -> dict[str, Any]:
    """``params`` with the project's ``bed`` written into a ``uses_bed``
    source's ``bed_width``/``bed_height`` (a copy; the input is never
    mutated). Identity for every other source, and when ``bed`` is None."""
    if bed is None or not getattr(src, "uses_bed", False):
        return params
    return {**params, "bed_width": float(bed[0]), "bed_height": float(bed[1])}


def effective_time_axis(src: Any) -> str | None:
    """Which param of this source is time, or None. Declared axis first;
    a module with a ``frame`` field falls back to it, which is what makes
    this a generalisation rather than a migration — every image generator
    predates the declaration and keeps working untouched."""
    fields = src.Params.model_fields
    axis = getattr(src, "time_axis", None)
    if axis and axis in fields:
        return axis
    return "frame" if "frame" in fields else None


_BENCH_MODES = {"new", "watch", "resume"}


def effective_bench(src: Any) -> dict[str, Any] | None:
    """Validated bench descriptor, including compatibility for older sources.

    Adapter names are deliberately open: the server transports an unfamiliar
    name unchanged so the frontend can explain that it has no matching UI.
    """
    declared = getattr(src, "bench", None)
    if declared is None:
        capabilities = set(getattr(src, "bench_capabilities", ()))
        if {"intervene", "branch"}.issubset(capabilities):
            declared = {"adapter": "second-reading", "version": 1,
                        "modes": ["new", "resume"]}
        elif effective_time_axis(src) is not None:
            declared = {"adapter": "process", "version": 1,
                        "modes": ["new", "watch"]}
        else:
            return None

    if not isinstance(declared, dict):
        raise ValueError(f"{src.id}: bench must be a descriptor object")
    adapter = declared.get("adapter")
    version = declared.get("version")
    modes = declared.get("modes")
    if not isinstance(adapter, str) or not adapter.strip():
        raise ValueError(f"{src.id}: bench adapter must be a nonempty string")
    if isinstance(version, bool) or not isinstance(version, int) or version <= 0:
        raise ValueError(f"{src.id}: bench version must be a positive integer")
    if not isinstance(modes, list) or any(not isinstance(mode, str) or mode not in _BENCH_MODES for mode in modes):
        raise ValueError(
            f"{src.id}: bench modes must be a list containing only new, watch, or resume"
        )
    return {"adapter": adapter, "version": version, "modes": list(modes)}


def fold_time_axis(src: Any, params: dict[str, Any], shift: float) -> dict[str, Any]:
    """``params`` with ``shift`` (in NORMALISED units, 0..1 across the axis's
    own bounds) folded into whichever param is this source's time axis.
    Returns a NEW dict; never mutates the input. A source with no axis, no
    bounds, or a zero shift comes back unchanged.

    The ONE place this arithmetic lives: ``Session._effective_gen_params``
    (per-layer offset/scrub) and ``tween.py``'s A/B parameter blend both call
    this rather than each folding a ``frame`` field by hand — that duplication
    is exactly how the tween path stayed hardcoded to ``frame`` after the
    layer path was generalised."""
    params = dict(params)
    if not shift:
        return params
    axis = effective_time_axis(src)
    if axis is None:
        return params
    field = src.Params.model_fields[axis]
    bounds = field_bounds(field)
    if bounds is None:
        return params
    lo, hi = bounds
    span = hi - lo
    current = params.get(axis, field.default)
    # A required field (no default) has PydanticUndefined rather than a real
    # value when unset in the stored params; treat it as the axis's own low
    # bound rather than raising on the arithmetic below.
    if current is PydanticUndefined:
        current = lo
    norm = (float(current) - lo) / span if span else 0.0
    value = lo + min(1.0, max(0.0, norm + shift)) * span
    value = min(hi, max(lo, value))
    if field.annotation is int:
        # An int axis must be handed an int: Pydantic v2 rejects a float for
        # an int field rather than truncating, so an unrounded fold 422s on a
        # scrub. int(round()) rounds to nearest (Python's round-half-to-even
        # at exact midpoints); nothing depends on the tie direction.
        value = int(round(value))
        # Re-clamp with INTEGER bounds, not the float ge/le: `le=8.6` on an
        # int field admits 8, not 9, so floor/ceil the float bounds to the
        # nearest valid int rather than reusing lo/hi — rounding `value` can
        # land outside that narrower integer range even after the float
        # clamp above, and Pydantic would 422 on the result.
        value = min(math.floor(hi), max(math.ceil(lo), value))
    params[axis] = value
    return params


class EffectContext(BaseModel):
    """What an effect may know about the layer it is shaping.

    ``translation`` is the layer transform's (e, f) component: noise-field
    effects sample their field at ``point - translation`` so dragging a layer
    around the canvas does not reshuffle its wobble. ``seed`` is stable per
    independent layer; Animate/keyframe copies share it to keep identical
    settings visually static. Use this seed for randomness, never derive a new
    seed from layer_id (which identifies the current output, not its field).
    ``page`` is the paper-guide rect (x, y, w, h — the bed when no guide is
    set), for effects whose geometry is page-relative (invert). ``None`` only
    in hand-built contexts; the resolve path always fills it.
    ``line_diameter_mm`` is the assigned pen's real mark width. Its default
    matches the compositor's unassigned-pen fallback so hand-built contexts
    and older callers retain the same behaviour.
    """

    layer_id: str = ""
    translation: tuple[float, float] = (0.0, 0.0)
    seed: int = 0
    page: tuple[float, float, float, float] | None = None
    line_diameter_mm: float = 0.2


class EffectModule(ABC):
    """One step of a layer's non-destructive effect stack.

    Must be pure: return new ``Path`` objects, never mutate the input — the
    compositor caches and re-runs stacks freely. Preserve each path's
    ``filled`` flag (and closure: keep first==last for closed paths) so
    occlusion masks survive the stack.
    """

    id: str
    label: str
    description: str = ""
    Params: type[BaseModel] = ModuleParams

    @abstractmethod
    def apply(self, paths: list[Path], params: BaseModel, ctx: EffectContext) -> list[Path]: ...

    def complete_params(self, params: dict[str, Any],
                        previous: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        """Complete a step's params before a layer keeps them (default: as
        given). `previous` is the params of every step of this same effect
        the layer kept before the edit (any order), so a module can carry
        captured state the editor didn't send. The Hand effect pins its
        library hand's hash here, so a later refreeze never changes a kept
        layer. Runs on every kept effect edit, slider drags included, so it
        must be cheap and must never raise."""
        return params

    def available(self) -> tuple[bool, str]:
        return True, ""


class TransformModule(ABC):
    """Maps a document to a new document. Must be pure: never mutate the input
    (the UI's before/after view depends on the input surviving intact)."""

    id: str
    label: str
    description: str = ""
    #: "reshape" | "optimize" | "layout" — UI grouping only, no semantics.
    category: str = "reshape"
    Params: type[BaseModel] = ModuleParams

    @abstractmethod
    def apply(self, doc: PathDocument, params: BaseModel) -> PathDocument: ...

    def available(self) -> tuple[bool, str]:
        """Override to declare unavailability (e.g. missing optional dep).
        Returns (ok, reason-if-not)."""
        return True, ""


_SOURCES: dict[str, SourceModule] = {}
_TRANSFORMS: dict[str, TransformModule] = {}
_EFFECTS: dict[str, EffectModule] = {}

# Parameters which describe captured interaction state rather than a reusable
# module setting.  Keep this list explicit: a newly added capture model should
# not silently become portable merely because its field happens to be hidden.
_PRESET_EXCLUSIONS: dict[tuple[str, str], tuple[str, ...]] = {
    ("source", "drawing"): ("strokes",),
    ("source", "brush"): ("strokes",),
    ("source", "shape"): ("ops",),
    ("source", "pen"): ("subpaths",),
    ("source", "second_reading"): ("events", "historical_stacks"),
    ("source", "magnetic_field"): ("magnets", "presets", "preset_sizes",
                                     "mix_x", "mix_y", "mix_active"),
    # a kept layer's library pins are captured state, not a portable setting
    # (and a Sampler's stored combination, a chorus layer's voice)
    ("source", "gesture_studies"): ("library", "pins", "sampled", "voice"),
    # a kept Hand step's library pin, for the same reason
    ("effect", "hand"): ("pin",),
}

_REPRESENTATIVE_PARAMS: dict[tuple[str, str], dict[str, Any]] = {
    ("source", "text"): {"text": "Aa"},
    ("source", "text_fill"): {"text": "Aa"},
    ("source", "drawing"): {"strokes": [[(18, 24, 0), (54, 9, .2), (88, 35, .4)]]},
    ("source", "brush"): {"strokes": [{"points": [(18, 22, 0), (48, 10, .2),
                                                       (82, 34, .4)], "radius": 6}]},
    ("source", "shape"): {"ops": [{"kind": "brush", "points": [
        (18, 22, 0), (48, 10, .2), (82, 34, .4)], "radius": 6}]},
    ("source", "pen"): {"subpaths": [{"anchors": [
        {"x": 15, "y": 35}, {"x": 45, "y": 8}, {"x": 85, "y": 34}]}]},
}


def preset_exclusions(kind: str, module_id: str) -> tuple[str, ...]:
    """Top-level interaction fields deliberately omitted from presets."""
    return _PRESET_EXCLUSIONS.get((kind, module_id), ())


def representative_params(kind: str, module_id: str, inst: Any) -> dict[str, Any]:
    return {**inst.Params().model_dump(),
            **_REPRESENTATIVE_PARAMS.get((kind, module_id), {}),
            **(getattr(inst, "representative_params", None) or {})}


def register_source(cls: type[SourceModule]) -> type[SourceModule]:
    inst = cls()
    if inst.id in _SOURCES:
        raise ValueError(f"duplicate source module id: {inst.id}")
    _SOURCES[inst.id] = inst
    return cls


def register_effect(cls: type[EffectModule]) -> type[EffectModule]:
    inst = cls()
    if inst.id in _EFFECTS:
        raise ValueError(f"duplicate effect module id: {inst.id}")
    _EFFECTS[inst.id] = inst
    return cls


def register_transform(cls: type[TransformModule]) -> type[TransformModule]:
    inst = cls()
    if inst.id in _TRANSFORMS:
        raise ValueError(f"duplicate transform module id: {inst.id}")
    _TRANSFORMS[inst.id] = inst
    return cls


def sources() -> dict[str, SourceModule]:
    return dict(_SOURCES)


def transforms() -> dict[str, TransformModule]:
    return dict(_TRANSFORMS)


def effects() -> dict[str, EffectModule]:
    return dict(_EFFECTS)


def get_source(module_id: str) -> SourceModule:
    try:
        return _SOURCES[module_id]
    except KeyError:
        raise KeyError(f"unknown source module: {module_id!r}") from None


def get_transform(module_id: str) -> TransformModule:
    try:
        return _TRANSFORMS[module_id]
    except KeyError:
        raise KeyError(f"unknown transform module: {module_id!r}") from None


def get_effect(module_id: str) -> EffectModule:
    try:
        return _EFFECTS[module_id]
    except KeyError:
        raise KeyError(f"unknown effect module: {module_id!r}") from None


# Intended input for the library filter, independent of the effect's output.
# A line effect may produce filled shapes (Ribbon/Fat tube); that does not
# make it a shape-input effect. Extensions may declare library_category.
_EFFECT_LIBRARY_CATEGORIES = {
    "bitmap": "agnostic", "coherent_jitter": "agnostic",
    "continue_strokes": "line", "contract_expand": "agnostic",
    "depth_displace": "agnostic", "eigen_fill": "shape",
    "eyelets": "line", "fat_tube": "line", "freehand": "line", "hand": "line",
    "hatch_fill": "shape", "invert": "shape", "multipass": "agnostic",
    "offset_fill": "shape", "offset_fill_v2": "shape",
    "parasite_line": "line", "perspective": "agnostic",
    "ribbon": "line", "smoothen": "agnostic",
}


def library_categories(inst, kind: str) -> list[str]:
    if kind == "effect":
        category = getattr(inst, "library_category",
                           _EFFECT_LIBRARY_CATEGORIES.get(inst.id, "agnostic"))
        if category not in {"line", "shape", "agnostic"}:
            raise ValueError(f"{inst.id}: invalid library category {category!r}")
        return [category]
    if kind != "source":
        return []
    # Traverse the schema (including $defs) to include nested image inputs.
    def image_input(node):
        if isinstance(node, dict):
            return node.get("format") == "asset" or any(image_input(v) for v in node.values())
        return isinstance(node, list) and any(image_input(v) for v in node)
    result = ["image" if image_input(inst.Params.model_json_schema()) else "procedural"]
    # Product working benches, not every generator with a temporal Watch view.
    if getattr(inst, "library_bench", inst.id in {
            "venation", "homeostat", "second_reading", "magnetic_field"}):
        result.append("bench")
    return result


def describe_modules() -> dict[str, list[dict[str, Any]]]:
    """Module catalogue for the frontend: ids, labels, categories and the
    JSON Schema of each module's params (drives auto-generated controls)."""

    def describe(inst, kind: str) -> dict[str, Any]:
        ok, reason = (True, "") if kind == "source" else inst.available()
        d: dict[str, Any] = {
            "id": inst.id,
            "label": inst.label,
            "description": inst.description,
            "schema": inst.Params.model_json_schema(),
            "defaults": inst.Params().model_dump(),
            "available": ok,
            "unavailable_reason": reason,
            "preset_exclusions": list(preset_exclusions(kind, inst.id)),
            "library_categories": library_categories(inst, kind),
            # A stable, editable example for library cards and thumbnail
            # generation. Modules may override it without changing the API.
            "representative_params": representative_params(kind, inst.id, inst),
        }
        if kind == "transform":
            d["category"] = inst.category
        if kind == "source":
            d["time_axis"] = effective_time_axis(inst)
            d["bench"] = effective_bench(inst)
            d["bench_capabilities"] = list(inst.bench_capabilities)
            # False: registered (existing layers resolve, resume works) but not
            # offered in the generator dropdown or browser (superseded).
            d["listed"] = bool(getattr(inst, "listed", True))
        return d

    return {
        "sources": [describe(m, "source") for m in _SOURCES.values()],
        "effects": [describe(m, "effect") for m in _EFFECTS.values()],
        "transforms": [describe(m, "transform") for m in _TRANSFORMS.values()],
    }


def load_builtin_modules() -> None:
    """Import every module in the sources / effects / transforms packages so
    their @register_* decorators run."""
    for pkg_name in ("axibridge.sources", "axibridge.effects", "axibridge.transforms"):
        pkg = importlib.import_module(pkg_name)
        for info in pkgutil.iter_modules(pkg.__path__):
            importlib.import_module(f"{pkg_name}.{info.name}")
