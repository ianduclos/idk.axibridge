"""The layer compositor — v2's spine.

A :class:`Project` is an ordered list of :class:`CanvasLayer` (list order =
z-order, last = top), each carrying provenance, an affine transform, a
non-destructive effect stack, a pen reference, and occlusion properties.
The compositor resolves the stack down to per-layer **resolved geometry** —
the geometry that actually gets drawn — and flattens it into the v1
:class:`PathDocument`, which the entire execution column consumes unchanged.

Resolve order per layer (user-confirmed decision):

    placed   = transform(source)        # canvas placement, plain affine
    shaped   = effect_stack(placed)     # effects in PAPER space: mm mean mm
    resolved = shaped − union of occluder masks ABOVE this layer

Occlusion notes:

* Masks are built from *shaped* (pre-clip) geometry — like physical opaque
  sheets, an occluder that is itself partially hidden still masks fully.
* Masks are computed once, in the shared design frame, **pen-invariant**: the
  per-pen nib offset is a plot-time toolpath compensation that brings every
  pen's ink *to* the design position, so one mask is correct for all pens.
  It is never folded into mask geometry.
* The mask of a filled path is its polygon; a stroke-only path masks as a
  swept band at its pen's line width. The layer's signed ``occlusion_margin``
  buffers the mask: positive opens a negative-space gap, negative lets lower
  layers bleed into the occluder deliberately.

Geometry engine is Shapely (already a vpype dependency): occult has no
signed margins, no per-layer occluder/receives flags and no stroke-band
masks, so the compositor talks to shapely directly.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import uuid
from collections import OrderedDict
from typing import Any, Literal, NamedTuple

import numpy as np
from pydantic import BaseModel, Field, PrivateAttr, model_validator
import shapely
from shapely.geometry import LineString, Point as ShPoint, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from .assets import asset_store
from .render_work import checkpoint
from .gencache import cache_budget_multiplier
from .model import Layer, Path, PathDocument, is_closed
from .registry import EffectContext, get_effect
from .stores import Pen

#: AxiDraw V3/A4 usable travel: the DEFAULT bed, in mm. A project carries its
#: own (``Project.bed``); a project saved before that field existed loads with
#: this one, so it resolves and plots exactly as before.
BED_WIDTH = 300.0
BED_HEIGHT = 218.0

#: the largest bed a project may have (mm): the machine envelope's own bound
BED_MAX_MM = 1200.0

#: Line width of a layer with no pen assigned: what the canvas draws it at, what
#: its effects read as the pen width, and the mask band of its stroke-only
#: occluder paths. 0.2 mm since 2026-11-19 (was 0.5).
DEFAULT_LINE_DIAMETER_MM = 0.2

INK = "#26241f"  # default ink colour when a layer has no pen


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class Affine(BaseModel):
    """SVG ``matrix(a b c d e f)``: x' = a·x + c·y + e, y' = b·x + d·y + f.

    The same six numbers drive the on-screen ``<g transform>`` and the
    server-side bake — the canvas editor and the compositor cannot disagree.
    """

    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    d: float = 1.0
    e: float = 0.0
    f: float = 0.0

    def apply(self, x: float, y: float) -> tuple[float, float]:
        return (self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f)

    @property
    def translation(self) -> tuple[float, float]:
        return (self.e, self.f)


class EffectStep(BaseModel):
    effect: str
    enabled: bool = True
    params: dict[str, Any] = Field(default_factory=dict)


class LayerSource(BaseModel):
    """Provenance: where a layer's source geometry comes from.

    ``generator`` layers keep id+params (re-editable; "regenerate" re-runs)
    *and* snapshot their output to an SVG in the project's ``sources/`` so the
    exact geometry survives generator-code drift. ``svg`` layers reference an
    uploaded file (verbatim copy in ``sources/``) and one layer within it.
    ``baked`` layers had their transform+effects consolidated into the source
    geometry; generator provenance (if any) is kept so "regenerate" can return
    them to live generator output. ``tween`` layers interpolate two sibling
    layers (see tween.py); their ``params`` hold a TweenParams dict and their
    geometry is re-materialised from the referenced layers at every resolve.
    """

    type: Literal["generator", "svg", "baked", "tween"]
    generator: str | None = None
    params: dict[str, Any] | None = None
    file: str | None = None          # project-relative: sources/<name>.svg
    svg_layer: int | None = None     # layer id within the uploaded SVG
    quantization_mm: float = 0.1


class CanvasLayer(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "layer"
    group_id: str | None = None
    inherited_visible: bool = True
    _effect_translation: tuple[float, float] | None = PrivateAttr(default=None)
    tween_input_transform: Affine = Field(default_factory=Affine)
    tween_reference_transforms: dict[str, Affine] = Field(default_factory=dict)
    tween_reference_baselines: dict[str, Affine] = Field(default_factory=dict)
    animation_owner_id: str | None = None
    visible: bool = True
    draw: bool = True
    source: LayerSource
    transform: Affine = Field(default_factory=Affine)
    effects: list[EffectStep] = Field(default_factory=list)
    effect_seed: int | None = Field(
        None, ge=0, le=4294967295,
        description="Stable effect randomness inherited by animation keyframes; null uses the layer ID",
        json_schema_extra={"hidden": True})
    pen_id: str | None = None
    occluder: bool = False
    receives_occlusion: bool = True
    occlude_groups: list[Literal["A", "B", "C", "D"]] = Field(
        default_factory=list,
        description="When this layer occludes: which groups it masks. EMPTY = "
                    "mask every receiver below (the classic global occluder); "
                    "otherwise only receivers listing any of these groups")
    receives_groups: list[Literal["A", "B", "C", "D"]] = Field(
        default_factory=list,
        description="Group channels this receiver listens to, ON TOP of the "
                    "global mask (additive semantics). EMPTY = receives only "
                    "ungrouped occlusion")

    @model_validator(mode="before")
    @classmethod
    def _migrate_occlusion_group(cls, data):
        """Load-time migration for projects saved when occlusion had a single
        shared ``occlusion_group`` letter: it meant both directions, so it
        becomes both lists."""
        if isinstance(data, dict):
            legacy = data.pop("occlusion_group", None)
            if legacy:
                data.setdefault("occlude_groups", [legacy])
                data.setdefault("receives_groups", [legacy])
        return data
    region: bool = Field(
        default=False,
        description="Affects below: this layer's placed silhouette becomes a "
                    "mask and its effect stack shapes the layers underneath, "
                    "clipped to the region — the layer itself is never drawn. "
                    "(Adjustment-layer model; see docs/IDEAS-oehlen-pass.md §2)")
    region_boundary: Literal["cut", "continuous"] = Field(
        default="cut",
        description="Region seam handling: 'cut' lifts the pen at every "
                    "boundary crossing; 'continuous' stitches each path below "
                    "back into ONE path — outside sections verbatim, inside "
                    "sections replaced by their effected geometry, the seam a "
                    "drawn connection wherever the effect moved the ends")
    occlusion_margin_mm: float = Field(default=0.0, ge=-20, le=20,
                                       description="Signed: + opens a gap, − bleeds under")
    frame_offset: float = Field(
        default=0.0, ge=-1.0, le=1.0,
        description="Added (normalised 0..1) to the generator's TIME AXIS — "
                    "the 'frame' of an image sequence, or whatever param a "
                    "generator declares — when sampling it (result clamped to "
                    "the axis's own bounds); layers can time-shift the same "
                    "clip/process, and interpolation layers lerp it")
    frame_follow: bool = Field(
        default=False,
        description="Time axis advances with the master timeline: effective "
                    "position = axis + frame_offset + master t (clamped to the "
                    "axis's own bounds); positions never move")


class PaperGuide(BaseModel):
    """Movable registration rectangle (where to tape the paper), machine frame.
    Default: A4 registered at the machine origin — physically landscape,
    because A4's long edge only fits the machine's X axis."""

    x: float = 0.0
    y: float = 0.0
    width: float = 297.0
    height: float = 210.0


PLOT_SIMPLIFY_BASELINE_MM = 0.01


class PlotOptions(BaseModel):
    """Plot-pass optimisation, applied to the resolved geometry of each pass
    (this replaces v1's user-arranged global pipeline)."""

    sort: bool = Field(default=True, title="Sort paths (minimise pen-up travel)")
    two_opt: bool = Field(
        default=True, title="Shorten travel further (2-opt)",
        description="A second pass over the sorted order that removes "
                    "crossings in the pen-up route: about a fifth less travel. "
                    "Skipped above 3000 paths in a layer, where it takes "
                    "longer than it saves.")
    sort_across_layers: bool = Field(
        default=False, title="Sort across layers of one pen",
        description="In a pass that uses a single pen, order the paths of "
                    "all its layers together instead of layer by layer. "
                    "Less travel; the layers no longer plot bottom to top.")
    merge: bool = Field(default=True, title="Merge near-coincident endpoints")
    # 0.05 mm (vpype's own default) is sub-visible: joins flattening seams
    # without chaining genuinely separate strokes into pen-down bridges the
    # preview never showed.
    merge_tolerance_mm: float = Field(default=0.05, ge=0.0, le=10.0, title="Merge tolerance (mm)")
    simplify: bool = Field(
        default=False, title="Coarser simplification",
        description="Every plot is simplified to 0.01 mm. Enable for a coarser tolerance.",
    )
    simplify_tolerance_mm: float = Field(default=0.05, ge=0.001, le=2.0, title="Extra simplify tolerance (mm)",
        description="The effective plotting tolerance is never below 0.01 mm.")
    reloop: bool = Field(default=False, title="Reloop closed paths (randomise seams)")
    crop: Literal["off", "guide", "bed", "custom"] = Field(
        default="off", title="Crop to",
        description="Clip plotted output (and exports/estimates) to: the paper "
                    "guide, the whole bed, or a custom rectangle")
    crop_margin_mm: float = Field(
        default=0.0, ge=0.0, le=100.0, title="Crop margin (mm)",
        description="Inward inset from the crop rectangle's edges")
    crop_x: float = Field(default=1.5, ge=0, le=1200, title="Custom crop x (mm)")
    crop_y: float = Field(default=4.0, ge=0, le=1200, title="Custom crop y (mm)")
    crop_w: float = Field(default=297.0, ge=1, le=1200, title="Custom crop width (mm)")
    crop_h: float = Field(default=210.0, ge=1, le=1200, title="Custom crop height (mm)")


class Bed(BaseModel):
    """The bed a project was made for (mm, machine frame, origin at home).
    The canvas is this rectangle. It is the drawing's, not the machine's:
    the plot handover refuses a drawing that does not fit the ACTIVE
    machine's bed (``manager.machine_bed``)."""

    width: float = Field(default=BED_WIDTH, ge=10, le=BED_MAX_MM, title="Bed width (mm)")
    height: float = Field(default=BED_HEIGHT, ge=10, le=BED_MAX_MM, title="Bed height (mm)")


class LayerGroup(BaseModel):
    inherited_visible: bool = True
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "Group"
    parent_id: str | None = None
    visible: bool = True
    transform: Affine = Field(default_factory=Affine)


class CaptureSnapshot(BaseModel):
    """Project/source state at capture time, excluding staging itself.

    Frozen staged sheets are the output tray. This snapshot is the optional
    recipe/source layer used later when two compatible captures generate an
    interpolated batch.
    """

    name: str = "untitled"
    layers: list[CanvasLayer] = Field(default_factory=list)
    groups: list[LayerGroup] = Field(default_factory=list)
    guide: PaperGuide = Field(default_factory=PaperGuide)
    view: Literal["portrait", "landscape"] = "portrait"
    pens_used: dict[str, Pen] = Field(default_factory=dict)
    backend_params: dict[str, dict[str, Any]] = Field(default_factory=dict)
    plot_options: PlotOptions = Field(default_factory=PlotOptions)
    source_geometry: dict[str, list[Path]] = Field(default_factory=dict)
    svg_files: dict[str, str] = Field(default_factory=dict)


class StagedPass(BaseModel):
    pen_id: str = ""
    name: str = "no pen"
    color: str = INK
    paths: int = 0
    points: int = 0
    pen_down_distance: float = 0.0


class StagedSheet(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "sheet"
    file: str | None = None  # project-relative: staging/<id>.svg
    passes: list[StagedPass] = Field(default_factory=list)


class CaptureGroup(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    name: str = "capture"
    kind: Literal["plot", "frame", "sheet", "batch"] = "sheet"
    format: dict[str, Any] = Field(default_factory=dict)
    sheets: list[StagedSheet] = Field(default_factory=list)
    snapshot: CaptureSnapshot | None = None
    source_capture_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class Project(BaseModel):
    version: int = 3
    name: str = "untitled"
    layers: list[CanvasLayer] = Field(default_factory=list)
    groups: list[LayerGroup] = Field(default_factory=list)
    guide: PaperGuide = Field(default_factory=PaperGuide)
    # Not display-only: changing it through Session.set_view() retroactively
    # re-orients every live "geometry"-oriented layer's transform to match
    # (session.py's _orientation_turn/_placement_transform). Never set this
    # field directly outside that method, or existing oriented layers go
    # stale relative to the new view.
    view: Literal["portrait", "landscape"] = "portrait"
    pens_used: dict[str, Pen] = Field(default_factory=dict)
    backend_params: dict[str, dict[str, Any]] = Field(default_factory=dict)
    plot_options: PlotOptions = Field(default_factory=PlotOptions)
    staging: list[CaptureGroup] = Field(default_factory=list)
    #: the bed this drawing was made for; change it through Session.set_bed
    bed: Bed = Field(default_factory=Bed)

    @model_validator(mode="after")
    def _animation_families(self):
        """Adopt only unmistakable old Animate families; validate explicit ownership."""
        import re
        by_id = {l.id: l for l in self.layers}
        refs = {}
        for layer in self.layers:
            if layer.source.type == "tween":
                p = layer.source.params or {}
                refs[layer.id] = list(p.get("keys") or [p.get("a"), p.get("b")])
        for owner, keys in refs.items():
            kids = [by_id.get(k) for k in keys]
            if (len(keys) >= 2 and len(set(keys)) == len(keys)
                    and all(k is not None and k.source.type != "tween"
                            and "animation_owner_id" not in k.model_fields_set
                            and not k.visible and re.search(r" ▸ [A-Z]$", k.name)
                            and k.name[:-4] == by_id[owner].name
                            and sum(k.id in rs for rs in refs.values()) == 1
                            for k in kids)):
                for kid in kids:
                    kid.animation_owner_id = owner
        for kid in self.layers:
            owner = kid.animation_owner_id
            if owner is None:
                continue
            if (owner not in refs or kid.id not in refs[owner]
                    or len(refs[owner]) < 2 or len(set(refs[owner])) != len(refs[owner])
                    or by_id[owner].animation_owner_id is not None
                    or kid.source.type == "tween"
                    or sum(kid.id in rs for rs in refs.values()) != 1):
                raise ValueError("invalid animation ownership")
            if any(by_id.get(k) is None or by_id[k].animation_owner_id != owner
                   for k in refs[owner]):
                raise ValueError("animation must own every keyframe")
            kid.visible = False
        self.normalize_animation_order()
        from .groups import validate_hierarchy
        validate_hierarchy(self)
        self.version = 3
        return self

    def normalize_animation_order(self) -> None:
        """Master position determines stack order; owned keys follow in time order."""
        by_id = {l.id: l for l in self.layers}
        ordered = []
        for layer in self.layers:
            if layer.animation_owner_id:
                continue
            if layer.source.type == "tween":
                p = layer.source.params or {}
                keys = p.get("keys") or [p.get("a"), p.get("b")]
                ordered.extend(by_id[k] for k in reversed(keys)
                               if k in by_id and by_id[k].animation_owner_id == layer.id)
            ordered.append(layer)
        self.layers = ordered

    def layer(self, layer_id: str) -> CanvasLayer:
        for lyr in self.layers:
            if lyr.id == layer_id:
                return lyr
        raise KeyError(f"unknown layer: {layer_id!r}")


# ---------------------------------------------------------------------------
# Compositor
# ---------------------------------------------------------------------------


def _layer_seed(layer_id: str) -> int:
    return int.from_bytes(hashlib.sha256(layer_id.encode()).digest()[:4], "big")


def layer_effect_seed(layer: CanvasLayer) -> int:
    """Legacy layers keep their field; animation copies can share that field."""
    return _layer_seed(layer.id) if layer.effect_seed is None else layer.effect_seed


def transform_paths(paths: list[Path], t: Affine) -> list[Path]:
    return [Path(points=[t.apply(x, y) for x, y in p.points], filled=p.filled) for p in paths]


def project_bed(project: Project | None) -> tuple[float, float]:
    """(width, height) of the project's bed; the default bed without a project."""
    if project is None:
        return (BED_WIDTH, BED_HEIGHT)
    return (project.bed.width, project.bed.height)


def guide_page(project: Project) -> tuple[float, float, float, float]:
    """The page rect page-relative effects see (paper guide, else full bed)."""
    g = project.guide
    if g is None:
        return (0.0, 0.0, *project_bed(project))
    return (g.x, g.y, g.width, g.height)


def _layer_ctx(layer: CanvasLayer,
               page: tuple[float, float, float, float] | None = None,
               line_diameter_mm: float = DEFAULT_LINE_DIAMETER_MM) -> EffectContext:
    return EffectContext(
        layer_id=layer.id,
        translation=layer._effect_translation or layer.transform.translation,
        seed=layer_effect_seed(layer),
        page=page,
        line_diameter_mm=line_diameter_mm,
    )


def _apply_effect_stack(paths: list[Path], steps: list[EffectStep], ctx: EffectContext) -> list[Path]:
    for step in steps:
        checkpoint()
        if not step.enabled:
            continue
        eff = get_effect(step.effect)
        ok, reason = eff.available()
        if not ok:
            raise RuntimeError(f"effect {step.effect!r} unavailable: {reason}")
        paths = eff.apply(paths, eff.Params(**step.params), ctx)
        checkpoint()
    return paths


def shape_layer(layer: CanvasLayer, source_paths: list[Path],
                page: tuple[float, float, float, float] | None = None,
                line_diameter_mm: float = DEFAULT_LINE_DIAMETER_MM) -> list[Path]:
    """transform → effect stack. Pure; caller caches."""
    placed = transform_paths(source_paths, layer.transform)
    return _apply_effect_stack(
        placed, layer.effects, _layer_ctx(layer, page, line_diameter_mm))


def build_mask(
    shaped: list[Path], line_diameter_mm: float, margin_mm: float
) -> BaseGeometry | None:
    """An occluder layer's mask: filled closed paths as polygons, everything
    else as a swept band at the pen's line width, buffered by the signed
    margin. Nested filled paths use even-odd parity, so an inner threshold
    contour becomes a hole instead of occluding as a solid island."""
    fill_polys: list[BaseGeometry] = []
    stroke_geoms: list[BaseGeometry] = []
    half = max(line_diameter_mm, 0.01) / 2.0
    for p in shaped:
        checkpoint()
        pts = p.points
        if p.filled and p.is_closed:
            poly = Polygon(pts)
            if not poly.is_valid:
                poly = poly.buffer(0)
            if not poly.is_empty:
                fill_polys.append(poly)
        elif len(pts) >= 2:
            stroke_geoms.append(LineString(pts).buffer(half))
        elif pts:
            stroke_geoms.append(ShPoint(pts[0]).buffer(half))
    geoms: list[BaseGeometry] = []
    if fill_polys:
        fill_mask: BaseGeometry | None = None
        sorted_polys = sorted(fill_polys, key=lambda g: g.area, reverse=True)
        for i, poly in enumerate(sorted_polys):
            checkpoint()
            pt = poly.representative_point()
            depth = sum(1 for parent in sorted_polys[:i] if parent.covers(pt))
            if depth % 2 == 0:
                fill_mask = poly if fill_mask is None else fill_mask.union(poly)
            elif fill_mask is not None:
                fill_mask = fill_mask.difference(poly)
        if fill_mask is not None and not fill_mask.is_empty:
            geoms.append(fill_mask)
    geoms.extend(stroke_geoms)
    if not geoms:
        return None
    mask = unary_union(geoms)
    if margin_mm:
        mask = mask.buffer(margin_mm)
    return None if mask.is_empty else mask


#: Vertices closer than this on both axes collapse in ``_dedupe``.
_DEDUPE_EPS = 1e-7


def _dedupe(pts: list[tuple[float, float]], eps: float = _DEDUPE_EPS) -> list[tuple[float, float]]:
    """Drop degenerate (sub-eps) segments — shapely's difference can emit
    near-coincident trailing vertices that break exact reproducibility."""
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - out[-1][0]) > eps or abs(p[1] - out[-1][1]) > eps:
            out.append(p)
    return out


#: Lines per vectorised GEOS call in ``clip_paths``. Output does not depend
#: on it; it only bounds how long a superseded preview runs before the next
#: ``checkpoint()`` can cancel it (32 kept the worst gap on real projects
#: near 20-40 ms at no measurable speed cost; 256 let it reach ~165 ms).
_CLIP_CHUNK = 32


def clip_paths(shaped: list[Path], mask: BaseGeometry) -> list[Path]:
    """Subtract a mask from pen-down geometry. Clipped fragments keep the
    source path's ``filled`` flag only if they survived intact and closed
    (an open fragment of a filled outline is just a line).

    Two cheap rejects run before the expensive part. ``difference`` is by far
    the most costly call in a resolve — with an occluder over a dense layer it
    was ~87% of total resolve time — and most paths in a typical project never
    touch the mask at all. A bounds check skips those for free, and a prepared
    ``intersects`` catches the ones inside the mask's bounding box but not its
    geometry. Both are pure filters: a path that cannot intersect the mask
    survives whole (as the same object), which is exactly what ``difference``
    would have returned.

    Vectorised (2026-11-19): building LineStrings one at a time and reading
    coordinates back cost more than GEOS itself, so every step runs on whole
    shapely/numpy arrays. Same GEOS calls on the same coordinates as the old
    per-path loop, so the output is identical piece for piece, bit for bit;
    ``tests/test_clip_paths_vectorised.py`` pins that.
    """
    if mask.is_empty:
        return list(shaped)
    # prepare() builds an index on the mask once; every later predicate call
    # against it is then much cheaper (Shapely 2 uses it implicitly).
    shapely.prepare(mask)
    n = len(shaped)
    if n == 0:
        return []
    mnx, mny, mxx, mxy = mask.bounds
    lens = np.fromiter((len(p.points) for p in shaped), dtype=np.intp, count=n)
    if not lens.all():
        raise ValueError("clip_paths: a path has no points")
    starts = np.zeros(n, dtype=np.intp)
    np.cumsum(lens[:-1], out=starts[1:])
    xy = np.fromiter(
        itertools.chain.from_iterable(
            itertools.chain.from_iterable(p.points for p in shaped)),
        dtype=np.float64, count=int(lens.sum()) * 2).reshape(-1, 2)

    # bounds reject, per path: exact min/max, same comparisons as before
    lo = np.minimum.reduceat(xy, starts, axis=0)
    hi = np.maximum.reduceat(xy, starts, axis=0)
    in_box = ~((hi[:, 0] < mnx) | (lo[:, 0] > mxx)
               | (hi[:, 1] < mny) | (lo[:, 1] > mxy))

    #: per source path: None = untouched (kept as the same object), else the
    #: list of pieces that replace it (empty = entirely hidden)
    fate: list[list[Path] | None] = [None] * n

    dots = np.flatnonzero(in_box & (lens == 1))
    if len(dots):
        covered = shapely.covers(mask, shapely.points(xy[starts[dots]]))
        for i in dots[covered]:
            fate[i] = []

    cand = np.flatnonzero(in_box & (lens >= 2))
    if len(cand):
        point_sel = np.repeat(in_box & (lens >= 2), lens)
        lines = shapely.linestrings(
            xy[point_sel], indices=np.repeat(np.arange(len(cand)), lens[cand]))
        for c0 in range(0, len(cand), _CLIP_CHUNK):
            checkpoint()
            chunk = lines[c0:c0 + _CLIP_CHUNK]
            src = cand[c0:c0 + _CLIP_CHUNK]
            hit = shapely.intersects(mask, chunk)
            if not hit.any():
                continue
            src = src[hit]
            for i in src:
                fate[i] = []
            parts, owner = shapely.get_parts(
                shapely.difference(chunk[hit], mask), return_index=True)
            ncoord = shapely.get_num_coordinates(parts)
            keep = (shapely.get_type_id(parts) == 1) & (ncoord >= 2)  # LineString
            parts, owner, ncoord = parts[keep], owner[keep], ncoord[keep]
            if not len(parts):
                continue
            coords = shapely.get_coordinates(parts)
            ends = np.cumsum(ncoord)
            begins = ends - ncoord
            # a piece needs _dedupe only if some consecutive pair would be
            # dropped by it (the exact negation of its keep test); otherwise
            # _dedupe is the identity and the Python loop can be skipped
            step = np.abs(np.diff(coords, axis=0))
            near = ~((step[:, 0] > _DEDUPE_EPS) | (step[:, 1] > _DEDUPE_EPS))
            cum = np.concatenate(([0], np.cumsum(near)))
            needs = (cum[ends - 1] - cum[begins]) > 0
            all_pts = list(map(tuple, coords.tolist()))
            for k in range(len(parts)):
                pts = all_pts[begins[k]:ends[k]]
                if needs[k]:
                    pts = _dedupe(pts)
                    if len(pts) < 2:
                        continue
                i = src[owner[k]]
                fate[i].append(Path(points=pts, filled=shaped[i].filled and is_closed(pts)))

    out: list[Path] = []
    for p, f in zip(shaped, fate):
        if f is None:
            out.append(p)
        else:
            out.extend(f)
    return out


def clip_paths_inside(shaped: list[Path], mask: BaseGeometry) -> list[Path]:
    """Intersection twin of ``clip_paths``: keep only the pieces INSIDE the
    mask. Same ``filled`` rule — a fragment keeps the flag only if it
    survived intact and closed."""
    out: list[Path] = []
    for p in shaped:
        checkpoint()
        if len(p.points) == 1:
            if mask.covers(ShPoint(p.points[0])):
                out.append(p)
            continue
        hit = LineString(p.points).intersection(mask)
        if hit.is_empty:
            continue
        pieces = getattr(hit, "geoms", [hit])
        for g in pieces:
            if g.geom_type != "LineString" or len(g.coords) < 2:
                continue
            pts = _dedupe([(float(x), float(y)) for x, y in g.coords])
            if len(pts) < 2:
                continue
            survived_closed = is_closed(pts)
            out.append(Path(points=pts, filled=p.filled and survived_closed))
    return out


def region_stitch_paths(
    shaped: list[Path], mask: BaseGeometry,
    steps: list["EffectStep"], ctx: EffectContext,
) -> list[Path]:
    """The 'continuous' region boundary: one input path → one output path.

    Each path is walked in its original order; sections outside the mask pass
    through verbatim, sections inside are replaced by their effected geometry,
    and everything is concatenated with no pen lift — the seam is a drawn
    connection, wherever the effect moved the piece's ends.

    Contract limitation, stated honestly: stitching needs the inside pieces to
    stay identifiable, so the effect stack runs once PER PIECE (unlike cut
    mode's one run over the whole inside set — seeded effects will differ).
    An effect that returns several paths for one piece (bitmap blocks,
    fat_tube rings) has them concatenated in output order into the stitch:
    connected is the promise, not pretty. ``filled`` follows the existing
    survived-closed rule on the stitched result.
    """
    def effected_points(pts: list[tuple[float, float]], filled: bool) -> list[tuple[float, float]]:
        piece = Path(points=pts, filled=filled and is_closed(pts))
        return [pt for f in _apply_effect_stack([piece], steps, ctx) for pt in f.points]

    out: list[Path] = []
    for p in shaped:
        checkpoint()
        if len(p.points) == 1:
            if not mask.covers(ShPoint(p.points[0])):
                out.append(p)
                continue
            pts = effected_points(p.points, p.filled)
            if pts:
                out.append(Path(points=_dedupe(pts), filled=False))
            continue
        line = LineString(p.points)
        inside_geom = line.intersection(mask)
        if inside_geom.is_empty:
            out.append(p)
            continue
        # collect every piece (both sides) with its position along the path,
        # so the stitch preserves the original travel order
        pieces: list[tuple[float, bool, list[tuple[float, float]]]] = []
        for geom, is_inside in ((line.difference(mask), False), (inside_geom, True)):
            for g in getattr(geom, "geoms", [geom]):
                if g.geom_type != "LineString" or len(g.coords) < 2:
                    continue
                pts = _dedupe([(float(x), float(y)) for x, y in g.coords])
                if len(pts) < 2:
                    continue
                pos = line.project(g.interpolate(0.5, normalized=True))
                pieces.append((pos, is_inside, pts))
        pieces.sort(key=lambda t: t[0])
        stitched: list[tuple[float, float]] = []
        for _, is_inside, pts in pieces:
            stitched.extend(effected_points(pts, p.filled) if is_inside else pts)
        if not stitched:
            continue
        stitched = _dedupe(stitched)
        survived_closed = is_closed(stitched)
        out.append(Path(points=stitched, filled=p.filled and survived_closed))
    return out


def line_diameter_for(layer: CanvasLayer, pens: dict[str, Pen]) -> float:
    pen = pens.get(layer.pen_id or "")
    return pen.line_diameter_mm if pen else DEFAULT_LINE_DIAMETER_MM


# ---------------------------------------------------------------------------
# Occlusion memo
# ---------------------------------------------------------------------------
#
# Occlusion is by far the most expensive stage of a resolve: with an occluder
# over a dense layer, ~87% of the time is inside shapely's ``difference``.
# It also ran unconditionally on every resolve, so idle re-renders (a preview
# refresh, an estimate, a tab switch) paid full price for geometry that had
# not changed.
#
# THE SAFETY ARGUMENT — a stale occlusion cache would make the tool draw
# something that is not true, so the key has to be provably complete:
#
# * The clip result for a layer is a pure function of exactly four things:
#   its shaped geometry, its ``receives_occlusion`` flag, which channels it
#   listens to, and the masks accumulated from the occluders ABOVE it.
#   ``layer.draw`` is deliberately NOT part of it — it selects between the
#   clip result and ``[]`` outside the memo.
# * A mask is a pure function of the occluder's shaped geometry, its pen line
#   diameter and its occlusion margin; which channel it lands in is its
#   ``occlude_groups``. All of those ride in the signature.
# * Geometry is identified by **object identity**, the same discipline the
#   shaped cache uses: modules are pure and geometry lists are replaced
#   wholesale, never mutated, so a changed list is always a NEW list.
# * ``id()`` reuse — the one way identity keys go wrong — cannot happen here
#   because every entry stores a strong reference to each list its key names.
#   A cached id therefore belongs to a live object, and no other live object
#   can share it, so an id match IS an object match.
# * Layer order rides in the signature implicitly: the accumulated tuple
#   records which occluders were seen above this layer, in order.
#
# Regions are the documented gap: step 1.5 replaces the shaped list of every
# layer under a visible region with a fresh list each resolve, so those layers
# (and anything they occlude) legitimately miss every time. That is slow, not
# wrong.
#
# ANIMATION (2026-08-11): every entry used to be pruned unless the CURRENT
# resolve touched it, which made the cache a one-frame memo — scrubbing back to
# a frame, or looping, rebuilt every mask and every clip. The cache now keeps
# entries across resolves and bounds itself with budgets instead: ``end()``
# drops only what belongs to layers that no longer exist, then evicts LRU until
# the budgets hold. LRU (not the random policy ``gencache`` uses) because
# scrubbing has strong local recency — neighbouring frames are revisited far
# more than a cyclic full-timeline replay of shapely masks.


#: Points of clip RESULT geometry retained across resolves (~130 B/point).
OCCLUSION_CLIP_BUDGET_POINTS = 3_000_000
#: Shapely coordinates retained across resolves, masks and unions together —
#: counted once per entry at insert (walking a MultiPolygon is not free).
OCCLUSION_MASK_BUDGET_COORDS = 2_000_000

#: Global recency stamp. Masks and unions live in two dicts but share one
#: budget, so picking the least-recently-used of the pair needs a comparable
#: clock; each dict stays recency-ordered (``move_to_end`` on hit) so only the
#: two heads are ever compared.
_occ_seq = itertools.count()


def _geom_coords(geom: BaseGeometry | None) -> int:
    """Shapely coordinate count: exterior + interior rings, recursively for
    multi-part geometries. The budget unit for masks and unions."""
    if geom is None or geom.is_empty:
        return 0
    parts = getattr(geom, "geoms", None)
    if parts is not None:
        return sum(_geom_coords(g) for g in parts)
    exterior = getattr(geom, "exterior", None)
    if exterior is not None:
        return len(exterior.coords) + sum(len(r.coords) for r in geom.interiors)
    return len(getattr(geom, "coords", ()))


def _path_points(paths: list[Path]) -> int:
    return sum(len(p.points) for p in paths)


def _sig_layer_ids(sig: tuple) -> set[str]:
    """Every layer id named anywhere in a (possibly nested) union signature.
    Signatures are tuples of ``(layer_id, id(shaped), diameter, margin)`` items,
    themselves nested one level for a multi-channel union, plus the ``"|"``
    marker — the only strings are layer ids and that marker."""
    out: set[str] = set()
    stack: list[Any] = [sig]
    while stack:
        el = stack.pop()
        if isinstance(el, tuple):
            stack.extend(el)
        elif isinstance(el, str) and el != "|":
            out.add(el)
    return out


class _Channel(NamedTuple):
    """One accumulating mask channel (the global one, or a group letter).

    ``sig`` is the hashable identity of everything folded in so far; ``refs``
    holds the geometry lists that ``sig`` names, keeping them alive so their
    ids cannot be recycled; ``mask`` is the union itself."""

    sig: tuple
    refs: tuple
    mask: BaseGeometry


class _ClipEntry(NamedTuple):
    subject: list[Path]     # keeps the clipped layer's shaped list alive
    refs: tuple             # keeps every occluder list named in the key alive
    result: list[Path]
    points: int


class _MaskEntry(NamedTuple):
    shaped: list[Path]      # keeps the list whose id() is in the key alive
    mask: BaseGeometry | None
    coords: int
    seq: int


class _UnionEntry(NamedTuple):
    refs: tuple             # keeps every list named in the signature alive
    mask: BaseGeometry
    coords: int
    seq: int


class OcclusionCache:
    """Session-owned memo for the occlusion stage. Content-keyed, so it needs
    no explicit invalidation — see the safety argument above. Entries survive
    across resolves (a scrub revisits frames); ``end()`` drops whatever belongs
    to deleted layers and then evicts LRU down to the budgets."""

    def __init__(self) -> None:
        #: (layer_id, id(shaped), diameter, margin) -> mask
        self._masks: "OrderedDict[tuple, _MaskEntry]" = OrderedDict()
        #: union signature -> merged mask
        self._unions: "OrderedDict[tuple, _UnionEntry]" = OrderedDict()
        #: (layer_id, (id(subject), occluder sig)) -> clip result
        self._clips: "OrderedDict[tuple[str, tuple], _ClipEntry]" = OrderedDict()

    def clear(self) -> None:
        self._masks.clear()
        self._unions.clear()
        self._clips.clear()

    # -- one resolve ------------------------------------------------------
    def begin(self) -> None:
        """Resolve boundary. Nothing to reset any more — recency is tracked
        per entry — but the call marks the span for future bookkeeping."""

    def end(self, live_layer_ids: set[str]) -> None:
        """Drop entries for layers that no longer exist, then enforce the
        budgets. NOT "drop what this resolve did not touch": that is exactly
        what made the cache single-frame."""
        for key in [k for k in self._clips if k[0] not in live_layer_ids]:
            del self._clips[key]
        for key in [k for k in self._masks if k[0] not in live_layer_ids]:
            del self._masks[key]
        for key in [k for k in self._unions
                    if not _sig_layer_ids(k) <= live_layer_ids]:
            del self._unions[key]
        self._evict()

    def _evict(self) -> None:
        clip_budget = int(OCCLUSION_CLIP_BUDGET_POINTS * cache_budget_multiplier())
        total = sum(e.points for e in self._clips.values())
        while total > clip_budget and self._clips:
            _k, victim = self._clips.popitem(last=False)  # LRU
            total -= victim.points
        mask_budget = int(OCCLUSION_MASK_BUDGET_COORDS * cache_budget_multiplier())
        total = (sum(e.coords for e in self._masks.values())
                 + sum(e.coords for e in self._unions.values()))
        while total > mask_budget and (self._masks or self._unions):
            # least recently used of the two dicts' heads — one shared budget
            m = next(iter(self._masks.values()), None)
            u = next(iter(self._unions.values()), None)
            if u is None or (m is not None and m.seq < u.seq):
                _k, victim = self._masks.popitem(last=False)
            else:
                _k, victim = self._unions.popitem(last=False)
            total -= victim.coords

    def mask(self, layer: CanvasLayer, shaped: list[Path],
             diameter: float, margin: float) -> BaseGeometry | None:
        key = (layer.id, id(shaped), diameter, margin)
        hit = self._masks.get(key)
        if hit is not None and hit.shaped is shaped:
            self._masks[key] = hit._replace(seq=next(_occ_seq))
            self._masks.move_to_end(key)
            return hit.mask
        built = build_mask(shaped, diameter, margin)
        checkpoint()
        self._masks[key] = _MaskEntry(shaped, built, _geom_coords(built), next(_occ_seq))
        self._masks.move_to_end(key)
        return built

    def union(self, sig: tuple, refs: tuple, geoms: list[BaseGeometry]) -> BaseGeometry:
        hit = self._unions.get(sig)
        if hit is not None:
            self._unions[sig] = hit._replace(seq=next(_occ_seq))
            self._unions.move_to_end(sig)
            return hit.mask
        merged = unary_union(geoms)
        checkpoint()
        self._unions[sig] = _UnionEntry(refs, merged, _geom_coords(merged), next(_occ_seq))
        self._unions.move_to_end(sig)
        return merged

    def clipped(self, layer_id: str, key: tuple, subject: list[Path],
                refs: tuple, mask: BaseGeometry) -> list[Path]:
        entry_key = (layer_id, key)
        hit = self._clips.get(entry_key)
        if hit is not None and hit.subject is subject:
            self._clips.move_to_end(entry_key)
            return hit.result
        result = clip_paths(subject, mask)
        checkpoint()
        self._clips[entry_key] = _ClipEntry(
            subject, refs, result, _path_points(result))
        self._clips.move_to_end(entry_key)
        return result


#: Points of shaped geometry retained across resolves, all layers together.
#: The entries also pin their SOURCE lists (see ``_ShapedEntry``), so the real
#: retention is roughly twice this; 3M points is ~0.4 GB at 130 B/point on a
#: pathological project and a few MB on a normal one.
SHAPED_CACHE_BUDGET_POINTS = 3_000_000

_shaped_seq = itertools.count()

#: Stand-in for "this layer has no source geometry". ONE shared object rather
#: than a fresh ``[]`` per resolve so its id is stable: the shape key hashes
#: ``id(src)``, and a fresh empty list every frame would mint a new cache entry
#: every frame (harmless when the cache held one slot per layer, an unbounded
#: trickle now that it holds many). Never mutated — nothing in the resolve path
#: writes into a source list.
_NO_SOURCE: list[Path] = []


class _ShapedEntry(NamedTuple):
    """One (layer, shape key) result.

    ``src`` is the strong reference that makes the key sound: ``_shape_key``
    hashes ``id(src)``, and a dropped source list could otherwise be collected
    and have its id recycled by a different list — a silently wrong hit. Same
    discipline as ``_ClipEntry``/``_MaskEntry``.

    ``seq`` is a global recency stamp: entries are bucketed per layer, so
    least-recently-used across all layers needs a comparable clock."""

    shaped: list[Path]
    src: list[Path]
    points: int
    seq: int


def _evict_shaped(cache: dict[str, "OrderedDict[str, _ShapedEntry]"],
                  protect: tuple[str, str]) -> None:
    """LRU-evict across every layer's entries until the point budget holds.
    Each layer's map is recency-ordered, so only the heads compete."""
    budget = int(SHAPED_CACHE_BUDGET_POINTS * cache_budget_multiplier())
    total = sum(e.points for m in cache.values() for e in m.values())
    while total > budget:
        oldest: tuple[int, str, str] | None = None
        for layer_id, m in cache.items():
            head = next(iter(m.items()), None)    # this layer's LRU entry
            if head is None or (layer_id, head[0]) == protect:
                continue
            if oldest is None or head[1].seq < oldest[0]:
                oldest = (head[1].seq, layer_id, head[0])
        if oldest is None:
            return
        _seq, layer_id, key = oldest
        total -= cache[layer_id].pop(key).points
        if not cache[layer_id]:
            del cache[layer_id]


def resolve_project(
    project: Project,
    source_geometry: dict[str, list[Path]],
    pens: dict[str, Pen],
    shaped_cache: dict[str, "OrderedDict[str, _ShapedEntry]"] | None = None,
    occlusion_cache: "OcclusionCache | None" = None,
) -> dict[str, list[Path]]:
    """Resolve every visible layer. Returns ``{layer_id: resolved paths}``.

    This is THE single source of truth: preview, per-layer estimates, and
    plotting all read their geometry from here — there is no second path.

    ``shaped_cache`` (optional, owned by the session) memoises the
    transform+effects stage per layer, keyed by a content hash, so dragging
    one layer doesn't re-run every other layer's effect stack.
    ``occlusion_cache`` (optional, likewise session-owned) memoises the far
    more expensive occlusion stage — see the safety argument above
    :class:`OcclusionCache`. Both are pure accelerators: passing neither
    produces byte-identical output, just slower.
    """
    from .groups import placed_project
    project = placed_project(project)
    # 1. shape every visible layer (cached). Region layers are skipped: their
    # effect stack is a payload for the layers below, never for themselves.
    page = guide_page(project)
    shaped: dict[str, list[Path]] = {}
    for layer in project.layers:
        checkpoint()
        if layer.animation_owner_id or not layer.visible or layer.region:
            continue
        src = source_geometry.get(layer.id, _NO_SOURCE)
        if shaped_cache is not None:
            diameter = line_diameter_for(layer, pens)
            key = _shape_key(layer, src, page, diameter)
            layer_map = shaped_cache.get(layer.id)
            if layer_map is None:
                layer_map = shaped_cache[layer.id] = OrderedDict()
            hit = layer_map.get(key)
            if hit is not None and hit.src is src:
                # SAME list object back, never a copy: occlusion keys on
                # id(shaped), so stable identity across frames is what lets the
                # occlusion memo hit on a revisited frame.
                layer_map[key] = hit._replace(seq=next(_shaped_seq))
                layer_map.move_to_end(key)
                shaped[layer.id] = hit.shaped
                continue
            out = shape_layer(layer, src, page, diameter)
            checkpoint()
            shaped[layer.id] = out
            layer_map[key] = _ShapedEntry(out, src, _path_points(out), next(_shaped_seq))
            layer_map.move_to_end(key)
            _evict_shaped(shaped_cache, (layer.id, key))
        else:
            shaped[layer.id] = shape_layer(
                layer, src, page, line_diameter_for(layer, pens))

    # 1.5 region layers ("affects below"), bottom -> top so an upper region
    # sees the output of a lower one (adjustment-layer stacking). The region's
    # placed silhouette clips every layer beneath it; the inside pieces run
    # the region's effect stack. This happens post-effect / pre-occlusion, so
    # region output (pixellated blocks, tubes…) still occludes normally.
    # Reassignment only — cached shaped lists are never mutated in place.
    for r_idx, region in enumerate(project.layers):
        checkpoint()
        if not (region.visible and region.region):
            continue
        placed = transform_paths(source_geometry.get(region.id, []), region.transform)
        mask = build_mask(placed, line_diameter_for(region, pens), 0.0)
        if mask is None:
            continue
        ctx = _layer_ctx(region, page, line_diameter_for(region, pens))
        for below in project.layers[:r_idx]:
            checkpoint()
            if below.id not in shaped:
                continue  # hidden, or itself a region
            if region.region_boundary == "continuous":
                shaped[below.id] = region_stitch_paths(
                    shaped[below.id], mask, region.effects, ctx)
                continue
            inside = clip_paths_inside(shaped[below.id], mask)
            if not inside:
                continue
            outside = clip_paths(shaped[below.id], mask)
            shaped[below.id] = outside + _apply_effect_stack(inside, region.effects, ctx)

    # 2. occlusion, top -> bottom, accumulating mask unions PER CHANNEL:
    # the global union (occluders with an EMPTY occlude_groups — these mask
    # every receiver) plus one union per group. An occluder with groups adds
    # its mask to each of them; a receiver is clipped by global ∪ every group
    # it listens to — additive semantics, all-empty behaves exactly as before.
    resolved: dict[str, list[Path]] = {}
    if occlusion_cache is not None:
        occlusion_cache.begin()
    try:
        #: accumulating channels: the global one plus one per group letter. Each
        #: carries the mask AND the identity of everything folded into it, which
        #: is what lets a receiver below decide whether its clip is still valid.
        global_ch: _Channel | None = None
        group_ch: dict[str, _Channel] = {}
        for layer in reversed(project.layers):
            checkpoint()
            if layer.animation_owner_id or not layer.visible:
                continue
            if layer.region:
                resolved[layer.id] = []  # a region is never drawn and never occludes
                continue
            s = shaped[layer.id]
            channels = [global_ch, *(group_ch[g] for g in layer.receives_groups if g in group_ch)]
            channels = [c for c in channels if c is not None]
            if layer.receives_occlusion and channels:
                parts = [c.mask for c in channels]
                sig = tuple(c.sig for c in channels)
                refs = tuple(r for c in channels for r in c.refs)
                if occlusion_cache is not None:
                    applicable = occlusion_cache.union(("|",) + sig, refs, parts)
                    clipped = occlusion_cache.clipped(
                        layer.id, (id(s), sig), s, refs, applicable)
                else:
                    clipped = clip_paths(s, unary_union(parts))
            else:
                clipped = s
            resolved[layer.id] = clipped if layer.draw else []
            if layer.occluder:
                diameter = line_diameter_for(layer, pens)
                margin = layer.occlusion_margin_mm
                if occlusion_cache is not None:
                    m = occlusion_cache.mask(layer, s, diameter, margin)
                else:
                    m = build_mask(s, diameter, margin)
                if m is not None:
                    item = (layer.id, id(s), diameter, margin)
                    targets = layer.occlude_groups or [None]
                    for g in targets:
                        prev = global_ch if g is None else group_ch.get(g)
                        if prev is None:
                            merged = _Channel((item,), (s,), m)
                        else:
                            grown_sig = prev.sig + (item,)
                            grown_refs = prev.refs + (s,)
                            grown_mask = (
                                occlusion_cache.union(grown_sig, grown_refs, [prev.mask, m])
                                if occlusion_cache is not None
                                else unary_union([prev.mask, m]))
                            merged = _Channel(grown_sig, grown_refs, grown_mask)
                        if g is None:
                            global_ch = merged
                        else:
                            group_ch[g] = merged
    finally:
        if occlusion_cache is not None:
            occlusion_cache.end({lay.id for lay in project.layers})
    checkpoint()
    return resolved


def _shape_key(layer: CanvasLayer, src: list[Path],
               page: tuple[float, float, float, float] | None = None,
               line_diameter_mm: float = DEFAULT_LINE_DIAMETER_MM) -> str:
    h = hashlib.sha256()
    h.update(str(id(src)).encode())  # source list identity: replaced wholesale on regen
    key_data = {
        "t": layer.transform.model_dump(),
        "e": [s.model_dump() for s in layer.effects],
        "origin": layer._effect_translation,
        # page-relative effects (invert) must re-run when the guide moves
        "p": page,
    }
    # Only an enabled effect can observe the pen width. Preserve the historic
    # key bytes for effect-free layers, including across pen switches.
    if any(s.enabled for s in layer.effects):
        key_data["d"] = line_diameter_mm
        key_data["seed"] = layer_effect_seed(layer)
        # An effect may read an image asset by name (depth_displace, bitmap…);
        # new bytes under the same name must re-run it. Same counter gencache
        # keys on. Any asset change re-shapes every layer with effects once.
        key_data["a"] = asset_store.version()
    h.update(json.dumps(key_data, sort_keys=True).encode())
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Flatten to the execution contract
# ---------------------------------------------------------------------------


def flatten_to_document(
    project: Project,
    resolved: dict[str, list[Path]],
    pens: dict[str, Pen],
    target: str = "all",
    pen_offsets: dict[str, tuple[float, float]] | None = None,
) -> PathDocument:
    """Resolved geometry → :class:`PathDocument` for the execution column.

    ``target`` is ``"all"``, a layer id, or ``"pen:<pen_id>"`` — every layer
    carrying that pen, which is how a multi-pen sheet is actually plotted:
    load a pen, plot everything it draws, swap, repeat. Addressing it by pen
    rather than by layer is the difference between one pass and remembering
    which four of fifteen layers were blue. A layer target plots that layer's
    *resolved* geometry, clipped by whatever occludes it; a pen target does
    the same for each of its layers, in document order.

    Deliberately NOT paired with a "done" ledger: a ledger records intent,
    paper records truth, and a stale one is exactly what authorises replotting
    over wet ink. What was SENT is already in the job log.

    ``pen_offsets``
    maps layer id → that layer's pen nib offset; the pass is translated by
    the *negative* of it — the plot-time toolpath compensation that registers
    multi-pen passes on the same sheet. Per layer, because an "all" pass may
    mix pens.
    """
    want_pen = target[4:] if target.startswith("pen:") else None
    out_layers: list[Layer] = []
    for i, layer in enumerate(project.layers):
        if want_pen is not None:
            if (layer.pen_id or "") != want_pen:
                continue
        elif target != "all" and layer.id != target:
            continue
        if layer.animation_owner_id or not layer.visible or layer.id not in resolved:
            continue
        paths = resolved[layer.id]
        ox, oy = (pen_offsets or {}).get(layer.id, (0.0, 0.0))
        if ox or oy:
            paths = [Path(points=[(x - ox, y - oy) for x, y in p.points], filled=p.filled)
                     for p in paths]
        pen = pens.get(layer.pen_id or "")
        out_layers.append(Layer(
            id=i + 1,
            name=layer.name,
            color=(pen.color if pen else INK),
            paths=paths,
        ))
    return PathDocument(
        layers=out_layers, width=project.bed.width, height=project.bed.height,
        source=f"{project.name} [{target}]",
    )
