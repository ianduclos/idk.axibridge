"""The plotting path, ONE of it: resolved geometry → the document the machine gets.

Everything between "the canvas's resolved drawing" and ``manager.start_plot``
lives here, as plain functions of a :class:`~axibridge.compose.Project` and
that project's resolved geometry. Two callers, one path:

* :class:`~axibridge.session.Session` (``plot_document``, ``_optimize``,
  ``effective_params``, …) passes its open project and its own resolve —
  the web app's ▶ Plot, ``/api/plan``, the sheet and tray passes;
* :mod:`axibridge.plot_handover` passes a transient project built from a
  drawing the native app hands over (``POST /api/plot/document``), with the
  native canvas's own resolve — Python never resolves that drawing again.

No function here resolves geometry, mutates its inputs, or touches a session.
The session methods are thin delegations kept for their many callers; do not
grow a second copy of any of this in either caller.
"""
from __future__ import annotations

from typing import Any

from . import compose
from .compose import Project
from .model import Path, PathDocument
from .render_work import checkpoint
from .stores import Pen, pen_library, settings_store
from .svg_io import doc_from_vpype, doc_to_vpype


def merged_pens(pens_used: dict[str, Pen]) -> dict[str, Pen]:
    """Library pens, with a project's snapshots as fallback for pens that
    travelled with the file but aren't in this machine's drawer."""
    merged = dict(pens_used)
    for pen in pen_library.all():
        merged[pen.id] = pen
    return merged


def pen_offsets(project: Project, pens: dict[str, Pen]) -> dict[str, tuple[float, float]]:
    """Layer id → its pen's nib offset under the machine's holder calibration
    (empty when the calibration is zero: compensation off)."""
    cal = settings_store.settings.holder_calibration
    if cal.is_zero:
        return {}
    out: dict[str, tuple[float, float]] = {}
    for layer in project.layers:
        pen = pens.get(layer.pen_id or "")
        if pen:
            out[layer.id] = cal.offset_for(pen.barrel_diameter_mm)
    return out


def plot_document(project: Project, resolved: dict[str, list[Path]],
                  pens: dict[str, Pen], target: str = "all") -> PathDocument:
    """What actually gets plotted: ``resolved`` flattened per layer for
    ``target`` (``"all"``, a layer id, or ``"pen:<pen_id>"``), pen-offset
    compensated, then plot-pass optimised."""
    doc = compose.flatten_to_document(project, resolved, pens, target,
                                      pen_offsets(project, pens))
    return optimize(project, doc, one_pen=_one_pen(project, resolved, target))


def _one_pen(project: Project, resolved: dict[str, list[Path]], target: str) -> bool:
    """Whether everything ``target`` plots is drawn with a single pen."""
    if target.startswith("pen:"):
        return True
    used = {layer.pen_id or "" for layer in project.layers
            if layer.visible and not layer.animation_owner_id and layer.id in resolved
            and (target == "all" or layer.id == target)}
    return len(used) <= 1


#: above this many paths in a layer the 2-opt pass is skipped: it is
#: quadratic (3 s at 5000 paths, 2 min at 30000 on the bench Mac, Nov 2026)
TWO_OPT_MAX_PATHS = 3000


def crop_rect(project: Project) -> tuple[float, float, float, float] | None:
    """The active crop rectangle (mode -> rect, inset by ``crop_margin_mm``
    on all four sides), or None when crop is off or the margin collapses
    the rect to non-positive width/height. Never raises."""
    opts = project.plot_options
    if opts.crop == "off":
        return None
    if opts.crop == "guide":
        g = project.guide
        x, y, w, h = g.x, g.y, g.width, g.height
    elif opts.crop == "bed":
        x, y, w, h = 0.0, 0.0, compose.BED_WIDTH, compose.BED_HEIGHT
    else:  # "custom"
        x, y, w, h = opts.crop_x, opts.crop_y, opts.crop_w, opts.crop_h
    m = opts.crop_margin_mm
    x, y = x + m, y + m
    w, h = w - 2 * m, h - 2 * m
    if w <= 0 or h <= 0:
        return None
    return (x, y, w, h)


def optimize(project: Project, doc: PathDocument, one_pen: bool = False) -> PathDocument:
    """The plot-pass optimiser under ``project.plot_options``: baseline +
    optional simplification per path, then crop / linemerge / reloop /
    linesort through vpype. ``one_pen`` says the document is a single-pen
    pass, which is what lets ``sort_across_layers`` fold its layers into one."""
    opts = project.plot_options
    if one_pen and opts.sort and opts.sort_across_layers and len(doc.layers) > 1:
        first = next((l for l in doc.layers if l.paths), doc.layers[0])
        doc = doc.model_copy(update={"layers": [first.model_copy(
            update={"paths": [p for l in doc.layers for p in l.paths]})]})
    rect = crop_rect(project)
    cmds: list[str] = []
    if rect is not None:
        x, y, w, h = rect
        cmds.append(f"crop {x}mm {y}mm {w}mm {h}mm")
    if opts.merge:
        cmds.append(f"linemerge --tolerance {opts.merge_tolerance_mm}mm")
    if opts.reloop:
        cmds.append("reloop")
    if opts.sort:
        busiest = max((len(layer.paths) for layer in doc.layers), default=0)
        cmds.append("linesort --two-opt"
                    if opts.two_opt and busiest <= TWO_OPT_MAX_PATHS else "linesort")
    # Baseline applies even when a saved project disabled simplification.
    # Simplify passages before sorting/merging so dense recordings do not
    # send hundreds of thousands of redundant vertices through vpype.
    from shapely.geometry import LineString

    tolerance = max(compose.PLOT_SIMPLIFY_BASELINE_MM,
                    opts.simplify_tolerance_mm if opts.simplify else 0.0)
    layers = []
    for layer in doc.layers:
        paths = []
        for path in layer.paths:
            checkpoint()
            if len(path.points) > 2:
                points = list(LineString(path.points).simplify(
                    tolerance, preserve_topology=False).coords)
                paths.append(path.model_copy(update={"points": points}))
            else:
                paths.append(path)
        layers.append(layer.model_copy(update={"paths": paths}))
    out = doc.model_copy(update={"layers": layers})
    if cmds and out.layers:
        import vpype_cli

        checkpoint()
        vdoc = vpype_cli.execute(" ".join(cmds), document=doc_to_vpype(out))
        checkpoint()
        out = doc_from_vpype(vdoc, source=doc.source)
        out.width, out.height = doc.width, doc.height
    return out


def params_for(project: Project, backend_id: str):
    """A backend's params: the machine-level store, overlaid by the project's."""
    from .machine import manager
    backend = manager.backends[backend_id]
    machine = settings_store.settings.backend_params.get(backend_id, {})
    stored = project.backend_params.get(backend_id, {})
    return backend.Params(**{**machine, **stored})


def apply_pen_overrides(params, pen: Pen | None):
    """Fold a pen's height overrides (pen_pos_down/up, when set) into the
    backend params. Pure — returns ``params`` unchanged when there is no
    pen or nothing to override."""
    if not pen:
        return params
    overrides: dict[str, Any] = {}
    if pen.pen_pos_down is not None and "pen_pos_down" in type(params).model_fields:
        overrides["pen_pos_down"] = pen.pen_pos_down
    if pen.pen_pos_up is not None and "pen_pos_up" in type(params).model_fields:
        overrides["pen_pos_up"] = pen.pen_pos_up
    for key in ("pen_z_down", "pen_z_up"):  # millimetre machines
        if getattr(pen, key) is not None and key in type(params).model_fields:
            overrides[key] = getattr(pen, key)
    return params.model_copy(update=overrides) if overrides else params


def effective_params(project: Project, pens: dict[str, Pen], backend_id: str,
                     target: str = "all", pen: Pen | None = None):
    """Backend params with a pen's height overrides applied. An explicit
    ``pen`` wins (a pen pass hands its pass pen directly); otherwise, when a
    single layer is targeted (the manual multi-pen unit of work) its pen's
    overrides apply."""
    params = params_for(project, backend_id)
    if pen is not None:
        return apply_pen_overrides(params, pen)
    if target != "all":
        try:
            layer = project.layer(target)
        except KeyError:
            return params
        return apply_pen_overrides(params, pens.get(layer.pen_id or ""))
    return params


def pass_order(project: Project, resolved: dict[str, list[Path]],
               target: str = "all") -> list[str]:
    """Pen ids (``""`` = no pen) of the pen passes ``target`` needs, in pass
    order: project z-order of each pen's first visible layer with geometry."""
    rank: dict[str, int] = {}
    for i, layer in enumerate(project.layers):
        if target != "all" and layer.id != target:
            continue
        if layer.visible and resolved.get(layer.id):
            rank.setdefault(layer.pen_id or "", i)
    return sorted(rank, key=lambda p: rank.get(p, 1 << 30))
