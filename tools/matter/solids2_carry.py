"""solids2 / carried by f from the exceptions pair (frozen copy of cut, around, serve from exceptions_refusal.py).

What it does: a line laid on a rectangle is drawn only where it is inside; where it goes out, the pen runs along the
rectangle's edge instead; at later exits the pen lifts; when patience runs out the whole border is drawn once.
Below the copy: serve_shape, the same rule for any outline, not only a rectangle (new in solids2).
"""
import numpy as np
from shapely.geometry import Polygon, Point, LineString

def cut(p, box):
    out = [p[0]]
    for a, b in zip(p[:-1], p[1:]):
        ts = [1.0]
        for k in (0, 1):
            for lim in (box[k], box[k + 2]):
                if (a[k] - lim) * (b[k] - lim) < 0:
                    ts.append((lim - a[k]) / (b[k] - a[k]))
        out += [a + t * (b - a) for t in sorted(ts)]
    return np.array(out)


def around(box, q):
    """Once round the whole boundary from the point of refusal and back to it (Art. 12)."""
    x0, y0, x1, y1 = box
    c = [np.array(v) for v in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    d = [abs(q[1] - y0), abs(q[0] - x1), abs(q[1] - y1), abs(q[0] - x0)]
    k = int(np.argmin(d))
    return [q] + [c[(k + 1 + i) % 4] for i in range(4)] + [q]


def serve(box, services, patience):
    """Serve the Deed on one Holding at each hearing. patience None is never."""
    lo, hi = np.array(box[:2]), np.array(box[2:])
    out, refused, wound = [], 0, False
    for p in services:
        q = cut(p, box)
        line, was_out = [np.clip(q[0], lo, hi)], False
        for a, b in zip(q[:-1], q[1:]):
            m = (a + b) / 2
            outside = bool((m < lo - 1e-9).any() or (m > hi + 1e-9).any())
            if outside and not was_out:
                refused += 1
                if patience is not None and refused >= patience:
                    line += around(box, np.clip(a, lo, hi))
                    wound = True
                    break
                if refused >= 2:                           # the pen rises where the Deed goes out
                    out.append(line)
                    line = []
            if outside and refused == 1:
                line.append(np.clip(b, lo, hi))
            elif not outside:
                if not line:
                    line = [a]
                line.append(b)
            was_out = outside
        out.append(line)
        if wound:
            break
    clean = []
    for l in out:
        l = np.array(l)
        if len(l) > 1:
            l = l[np.r_[True, np.abs(np.diff(l, axis=0)).sum(1) > 1e-6]]
        if len(l) > 1:
            clean.append(l)
    return clean, refused, wound


def serve_shape(G, services, patience=None, step=None, lift_at=2, inset=0.0):
    """serve(), for a shapely Polygon G. services: polylines. Returns pieces, refused, wound.
    While outside, the pen stands at the nearest point of G's edge. From the lift_at-th exit on, it lifts instead."""
    from shapely import contains_xy
    E = (G.buffer(-inset) if inset else G); E = max(getattr(E, "geoms", [E]), key=lambda q: q.area); ring = E.exterior
    step = step or ring.length / 1500; out, refused, wound = [], 0, False
    for p in services:
        p = np.asarray(p, float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        t = np.unique(np.r_[np.arange(0, d[-1], step), d]); q = np.c_[np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])]
        ins = contains_xy(E, q[:, 0], q[:, 1]); line, was_out = [], False
        for k in range(len(q)):
            if ins[k]:
                line.append(q[k]); was_out = False; continue
            if not was_out:
                refused += 1
                if patience is not None and refused >= patience:
                    s0 = ring.project(Point(q[k])); L = ring.length
                    line += [np.array(ring.interpolate((s0 + u) % L).coords[0]) for u in np.arange(0, L + step, step)]; wound = True; break
                if refused >= lift_at and line: out.append(line); line = []
            if refused < lift_at: line.append(np.array(ring.interpolate(ring.project(Point(q[k]))).coords[0]))
            was_out = True
        out.append(line)
        if wound: break
    return [np.array(l) for l in out if len(l) > 1], refused, wound
