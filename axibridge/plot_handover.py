"""Plotting a drawing the native app hands over (native/DOCUMENT.md section G, option 1).

The native app resolves its document itself and sends what its canvas shows:
per layer, in drawing order, the exact resolved geometry at full f64
precision, plus the pens, plot options and backend params the document holds.
This module turns that into a transient :class:`~axibridge.compose.Project`
(layers whose source is ``baked``; never the session's project) and the
matching ``resolved`` map, then runs :mod:`axibridge.plotting` on them — the
same functions ``Session.plot_document`` and ``Session.effective_params``
run. Python never resolves the drawing again, and nothing here touches the
session, its project or its undo history.

Geometry wire format, per layer (``geometry``: standard base64, padded): the
paths encoding of :func:`axibridge.door.encode_paths`, all little endian::

    u64 path_count
    path_count x { u8 filled (0|1) · u64 n (>= 1) · n x (f64 x, f64 y) }

Decoding is strict: the buffer must be consumed exactly, ``filled`` must be 0
or 1, every path has at least one point, every coordinate is finite.
"""
from __future__ import annotations

import base64
import binascii
import math
import struct
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from . import compose, plotting
from .compose import Bed, CanvasLayer, LayerSource, PaperGuide, PlotOptions, Project
from .model import Path, PathDocument
from .stores import Pen

#: the default bed (the AxiDraw V3's). The hard limit of a handover is the
#: ACTIVE machine's bed (``manager.machine_bed``), not this; this is only the
#: document's bed when the handover does not name one.
BED = (compose.BED_WIDTH, compose.BED_HEIGHT)


class HandoverLayer(BaseModel):
    """One layer of the drawing, in drawing order (first = bottom)."""
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=128)
    name: str = Field(default="layer", max_length=512)
    pen_id: str | None = Field(default=None, max_length=128)
    #: a hidden layer is skipped, as the session skips one; it still counts
    #: in the drawing order (the plotted layers are numbered by position)
    visible: bool = True
    #: base64 of the paths encoding (module docstring); None = this layer
    #: resolved to nothing (a region layer, say) and is skipped
    geometry: str | None = None


class PlotHandover(BaseModel):
    """The body of ``POST /api/plot/document`` and ``POST /api/plan/document``."""
    model_config = ConfigDict(extra="forbid")

    #: the document's name: only the plotted document's ``source`` label
    name: str = Field(default="untitled", max_length=512)
    layers: list[HandoverLayer]
    #: pen snapshots the document carries, keyed by pen id; this machine's pen
    #: library wins over them, exactly as for the web app's project
    pens_used: dict[str, Pen] = Field(default_factory=dict)
    plot_options: PlotOptions
    #: per-backend params stored in the document; the machine-level store
    #: fills what they leave out
    backend_params: dict[str, dict[str, Any]] = Field(default_factory=dict)
    #: the paper guide; required when ``plot_options.crop`` is "guide"
    guide: PaperGuide | None = None
    #: display-only here (the plotted geometry is already in machine frame)
    view: Literal["portrait", "landscape"] = "portrait"
    #: the document's bed (``Project.bed``): what ``plot_options.crop == "bed"``
    #: crops to and the plotted document's size; left out = the default bed.
    #: It is never the hard limit: that is the active machine's bed.
    bed: Bed | None = None
    #: "all", a layer id of this drawing, or "pen:<pen id>" (one pen pass;
    #: "pen:" is the no-pen pass)
    target: str = Field(default="all", max_length=160)


def decode_geometry(text: str) -> list[Path]:
    """Base64 paths encoding → paths, strictly (module docstring)."""
    try:
        buf = base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError(f"geometry is not valid base64: {e}") from None
    pos = 0

    def take(n: int) -> bytes:
        nonlocal pos
        if n < 0 or pos + n > len(buf):
            raise ValueError("geometry is truncated")
        out = buf[pos:pos + n]
        pos += n
        return out

    (count,) = struct.unpack("<Q", take(8))
    paths: list[Path] = []
    for _ in range(count):
        filled, n = struct.unpack("<BQ", take(9))
        if filled not in (0, 1):
            raise ValueError(f"geometry: filled flag must be 0 or 1, not {filled}")
        if n == 0:
            raise ValueError("geometry: a path has no points")
        if n > (len(buf) - pos) // 16:
            raise ValueError("geometry is truncated")
        arr = np.frombuffer(take(16 * n), dtype="<f8").reshape(n, 2)
        if not np.isfinite(arr).all():
            raise ValueError("geometry: a coordinate is not finite")
        paths.append(Path(points=[tuple(p) for p in arr.tolist()], filled=filled == 1))
    if pos != len(buf):
        raise ValueError(f"geometry has {len(buf) - pos} trailing bytes")
    return paths


def encode_geometry(paths: list[Path]) -> str:
    """The inverse of :func:`decode_geometry` (tests, and any Python client)."""
    from .door import encode_paths
    return base64.b64encode(encode_paths(paths)).decode("ascii")


class Handover:
    """A validated handed-over drawing, as the plotting path consumes it."""

    def __init__(self, body: PlotHandover):
        ids = [layer.id for layer in body.layers]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate layer ids in the drawing")
        for key, pen in body.pens_used.items():
            if key != pen.id:
                raise ValueError(f"pens_used key {key!r} differs from its pen's id {pen.id!r}")
        opts = body.plot_options
        for what, model in (("plot_options", opts), ("guide", body.guide)):
            for field, value in (model.model_dump() if model is not None else {}).items():
                if isinstance(value, float) and not math.isfinite(value):
                    raise ValueError(f"{what}.{field} is not a finite number")
        if opts.crop == "guide" and body.guide is None:
            raise ValueError("plot_options.crop is 'guide' but no guide was sent")
        target = body.target
        if target != "all" and not target.startswith("pen:") and target not in ids:
            raise ValueError(f"unknown target {target!r}: 'all', a layer id of the drawing, "
                             "or 'pen:<pen id>'")
        self.pens = plotting.merged_pens(body.pens_used)
        for layer in body.layers:
            if layer.pen_id and layer.pen_id not in self.pens:
                raise ValueError(f"layer {layer.id!r} uses pen {layer.pen_id!r}, which is neither "
                                 "in pens_used nor in this machine's pen library")
        self.target = target
        self.project = Project(
            name=body.name,
            layers=[CanvasLayer(id=l.id, name=l.name, pen_id=l.pen_id, visible=l.visible,
                                source=LayerSource(type="baked")) for l in body.layers],
            guide=body.guide or PaperGuide(),
            view=body.view,
            pens_used=dict(body.pens_used),
            backend_params={k: dict(v) for k, v in body.backend_params.items()},
            plot_options=opts,
            bed=body.bed or Bed(),
        )
        self.resolved: dict[str, list[Path]] = {
            l.id: decode_geometry(l.geometry) for l in body.layers if l.geometry is not None}

    def document(self) -> PathDocument:
        """The plot document: ``Session.plot_document``'s path on this drawing."""
        return plotting.plot_document(self.project, self.resolved, self.pens, self.target)

    def pass_pen(self) -> Pen | None:
        """The pen of a ``pen:<id>`` target (None for "all", a layer, or the no-pen pass)."""
        if self.target.startswith("pen:"):
            return self.pens.get(self.target[4:]) if self.target[4:] else None
        return None

    def params(self, backend_id: str):
        """Motion params: a pen pass wears its pen's heights, as a sheet or tray
        pass does; a layer target its layer's pen; "all" none."""
        return plotting.effective_params(self.project, self.pens, backend_id,
                                         self.target, pen=self.pass_pen())

    def passes(self) -> list[dict[str, Any]]:
        """The guided pass queue for the whole drawing: one entry per pen, in
        pass order, each with the ``target`` that plots it."""
        out = []
        for pid in plotting.pass_order(self.project, self.resolved, "all"):
            pen = self.pens.get(pid)
            out.append({"pen_id": pid, "name": pen.name if pen else "no pen",
                        "color": pen.color if pen else compose.INK, "target": f"pen:{pid}"})
        return out


def summary(doc: PathDocument) -> dict[str, int]:
    return {"layers": len(doc.layers), "paths": sum(len(l.paths) for l in doc.layers),
            "points": sum(len(p.points) for l in doc.layers for p in l.paths)}
