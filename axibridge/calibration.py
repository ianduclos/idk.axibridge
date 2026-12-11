"""Physical calibration routines (each done once against the real machine).

**Holder offset calibration** — the V-cradle holder self-centres every barrel
on the vee's bisector, so a pen's nib offset is a single fixed direction in
carriage space scaled by barrel diameter. The wizard:

1. plot a registration mark with pen 1 (calipered diameter d₁);
2. swap to pen 2 (diameter d₂), plot the same mark;
3. caliper the on-paper displacement (Δx, Δy) of mark 2 relative to mark 1,
   in machine axes (x along the machine's long edge, y toward the user —
   same frame as the canvas);
4. ``vector = (Δx, Δy) / (d₂ − d₁)`` — one measurement captures both the
   bisector direction and the magnitude per mm of diameter.

Compensation then translates each pass by ``−vector × barrel_diameter``. The
constant part of the seating offset (same for every pen) cancels — only the
diameter-proportional term misregisters passes, and that's what this removes.
A zero vector disables compensation (deliberate, for when raw seating
misregistration is wanted as an artifact).

**Pen height testing** is interactive (live param changes + pen/stroke
actuation through the existing backend ops); only the test-stroke geometry is
built here, and the UUNA TEK's pen-height ladder (one stroke per height).
"""

from __future__ import annotations

import math

from .model import Layer, Path, PathDocument
from .stores import HolderCalibration


def registration_mark(cx: float = 40.0, cy: float = 40.0) -> PathDocument:
    """A small crosshair + circle, plotted at a fixed bed position so two
    pens' marks can be compared with calipers."""
    arm = 6.0
    r = 3.0
    circle = [
        (cx + r * math.cos(t * math.pi / 18), cy + r * math.sin(t * math.pi / 18))
        for t in range(37)
    ]
    paths = [
        Path(points=[(cx - arm, cy), (cx + arm, cy)]),
        Path(points=[(cx, cy - arm), (cx, cy + arm)]),
        Path(points=circle),
    ]
    return PathDocument(
        layers=[Layer(id=1, name="registration mark", color="#26241f", paths=paths)],
        width=300, height=218, source="holder calibration mark",
    )


def test_stroke(x: float = 20.0, y: float = 20.0, length: float = 20.0) -> PathDocument:
    """A short line for verifying pen contact and line quality at the current
    heights."""
    return PathDocument(
        layers=[Layer(id=1, name="test stroke", color="#26241f",
                      paths=[Path(points=[(x, y), (x + length, y)])])],
        width=300, height=218, source="pen height test stroke",
    )


#: the UUNA TEK's pen travel, as bounded by UunatekParams.pen_z_down (0..12 mm)
Z_MIN_MM, Z_MAX_MM = 0.0, 12.0


def z_heights(z_start: float, z_step: float, count: int) -> list[float]:
    """``count`` pen-down heights from ``z_start`` in steps of ``z_step`` mm.
    Refuses a count outside 1..20, a step that does not go down, or a ladder
    that would leave the pen's travel (a clamp would repeat strokes at the
    limit and hide the mistake)."""
    if not 1 <= count <= 20:
        raise ValueError(f"count must be 1..20 (got {count})")
    if not z_step > 0:
        raise ValueError(f"z_step must be above 0 mm (got {z_step:g})")
    heights = [round(z_start + i * z_step, 3) for i in range(count)]
    if heights[0] < Z_MIN_MM or heights[-1] > Z_MAX_MM:
        raise ValueError(f"the ladder runs {heights[0]:g}..{heights[-1]:g} mm, outside the pen's "
                         f"{Z_MIN_MM:g}..{Z_MAX_MM:g} mm; lower the start, the step or the count")
    return heights


def z_ladder(heights: list[float], x: float = 20.0, y: float = 20.0,
             length: float = 15.0, spacing: float = 5.0) -> PathDocument:
    """The pen-height ladder for a millimetre-Z machine (UUNA TEK bring-up,
    docs/UUNATEK.md step 4): one short vertical stroke per height, side by
    side left to right, one layer each (layer id i+1 draws at heights[i]).
    The heights themselves travel in the job's params
    (``UunatekParams.layer_pen_z_down``), never in this geometry."""
    layers = [
        Layer(id=i + 1, name=f"Z {z:g} mm", color="#26241f",
              paths=[Path(points=[(x + i * spacing, y), (x + i * spacing, y + length)])])
        for i, z in enumerate(heights)
    ]
    return PathDocument(layers=layers, width=300, height=218, source="pen height ladder")


def compute_holder_vector(
    diameter_1: float, diameter_2: float, dx_mm: float, dy_mm: float
) -> HolderCalibration:
    """``(Δx, Δy) / (d₂ − d₁)`` with sanity checks."""
    dd = diameter_2 - diameter_1
    if abs(dd) < 0.5:
        raise ValueError(
            "pen diameters are too close to calibrate from "
            f"(Δd = {dd:.2f} mm); use two pens at least 0.5 mm apart"
        )
    return HolderCalibration(dx_per_mm=dx_mm / dd, dy_per_mm=dy_mm / dd)
