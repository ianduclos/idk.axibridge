"""mechanism (Fable half): a small flat-drafting kit.

Parts are shapely polygons with a height z. A Scene draws each part's outline,
solid where nothing lies over it and (if asked) dashed where something does:
the hidden-line convention, obeyed by geometry and not by hand.
"""
import math

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import linemerge, unary_union

RES = 24


# ---------- geometry -> polylines
def lines(g):
    if g is None or g.is_empty:
        return []
    t = g.geom_type
    if t in ("LineString", "LinearRing"):
        return [np.asarray(g.coords, float)]
    if t == "Polygon":
        return lines(g.boundary)
    if t == "Point" or t == "MultiPoint":
        return []
    out = []
    for h in g.geoms:
        out += lines(h)
    return out


def merged(g):
    if g.is_empty:
        return g
    if g.geom_type == "MultiLineString":
        return linemerge(g)
    if g.geom_type == "GeometryCollection":
        ls = [h for h in g.geoms if h.geom_type in ("LineString", "MultiLineString")]
        if not ls:
            return LineString()
        return linemerge(unary_union(ls))
    return g


def plen(p):
    return float(np.hypot(*np.diff(p, axis=0).T).sum())


def sub(p, s0, s1):
    """Piece of polyline p between arc lengths s0 and s1."""
    d = np.hypot(*np.diff(p, axis=0).T)
    c = np.concatenate([[0], np.cumsum(d)])
    s0, s1 = max(0.0, s0), min(c[-1], s1)
    if s1 <= s0:
        return None
    xs = np.interp([s0, s1], c, p[:, 0])
    ys = np.interp([s0, s1], c, p[:, 1])
    m = (c > s0) & (c < s1)
    return np.vstack([[xs[0], ys[0]], p[m], [xs[1], ys[1]]])


def dash(p, pat=(2.2, 1.3), phase=0.0):
    """Cut polyline into dashes. pat = on, off, on, off ..."""
    L = plen(p)
    out, s, i = [], -phase, 0
    while s < L:
        a = pat[i % len(pat)]
        if i % 2 == 0:
            q = sub(p, s, s + a)
            if q is not None and len(q) >= 2:
                out.append(q)
        s += a
        i += 1
    return out


def centre(p, q, over=4.0, w=0.18):
    """Chain (long-short) centre line through p, q, overshooting both ends."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    u = (q - p) / (np.linalg.norm(q - p) + 1e-9)
    l = np.vstack([p - u * over, q + u * over])
    return [{"p": d, "w": w} for d in dash(l, (9, 1.2, 1.2, 1.2))]


def cross(c, r, w=0.18, ang=0.0):
    """Centre mark of a hole."""
    c = np.asarray(c, float)
    out = []
    for a in (ang, ang + math.pi / 2):
        u = np.array([math.cos(a), math.sin(a)])
        out += centre(c - u * r, c + u * r, over=r * 0.45, w=w)
    return out


# ---------- shapes
def circle(c, r):
    return Point(float(c[0]), float(c[1])).buffer(r, RES)


def stadium(p, q, r):
    return LineString([tuple(p), tuple(q)]).buffer(r, RES)


def rrect(cx, cy, w, h, ang=0.0, fillet=0.0):
    b = box(-w / 2 + fillet, -h / 2 + fillet, w / 2 - fillet, h / 2 - fillet)
    if fillet > 0:
        b = b.buffer(fillet, RES)
    return affinity.translate(affinity.rotate(b, ang, origin=(0, 0)), cx, cy)


def poly(pts):
    return Polygon([tuple(p) for p in pts])


def ngon(c, r, n, ang=0.0):
    a = np.arange(n) * 2 * math.pi / n + math.radians(ang)
    return Polygon(np.c_[c[0] + r * np.cos(a), c[1] + r * np.sin(a)])


def bar(p, q, r, hole=None):
    """Link: stadium with a pin hole at each end."""
    s = stadium(p, q, r)
    if hole:
        s = s.difference(circle(p, hole)).difference(circle(q, hole))
    return s


def rot(g, deg, c):
    return affinity.rotate(g, deg, origin=(float(c[0]), float(c[1])))


def mov(g, dx, dy):
    return affinity.translate(g, dx, dy)


# ---------- kinematics
def circ_x(p0, r0, p1, r1, sign=1):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = np.linalg.norm(p1 - p0)
    if d > r0 + r1 or d < abs(r0 - r1) or d < 1e-9:
        return None
    a = (r0 * r0 - r1 * r1 + d * d) / (2 * d)
    h = math.sqrt(max(r0 * r0 - a * a, 0.0))
    e = (p1 - p0) / d
    return p0 + a * e + sign * h * np.array([-e[1], e[0]])


def fourbar(A, D, a, b, c, th, sign=1):
    """Crank A-B (a), coupler B-C (b), rocker C-D (c). Returns B, C or None."""
    A, D = np.asarray(A, float), np.asarray(D, float)
    B = A + a * np.array([math.cos(th), math.sin(th)])
    C = circ_x(B, b, D, c, sign)
    return (B, C) if C is not None else None


def on_coupler(B, C, u, v):
    e = C - B
    return B + u * e + v * np.array([-e[1], e[0]])


# ---------- scene
class Scene:
    def __init__(self):
        self.parts = []
        self.free = []
        self._z = 0

    def add(self, g, z=None, w=0.4, hid=True, marks=None, show=True):
        """g: polygon. marks: lineal geometry drawn on the part's face."""
        if z is None:
            self._z += 1
            z = self._z
        else:
            self._z = max(self._z, z)
        self.parts.append(dict(g=g, z=z, w=w, hid=hid, marks=marks, show=show))
        return g

    def line(self, p, w=0.3):
        self.free.append({"p": np.asarray(p, float), "w": w})

    def extend(self, strokes):
        self.free += strokes

    def render(self, hidden=True, hw=0.2, pat=(1.6, 1.1), minlen=0.25, through=False):
        out = []
        ps = sorted(self.parts, key=lambda d: d["z"])
        for p in ps:
            if not p["show"]:
                continue
            above = [q["g"] for q in ps if q["z"] > p["z"]]
            b = p["g"].boundary
            if p["marks"] is not None:
                b = unary_union([b, p["marks"]])
            if above and not through:
                cov = unary_union(above)
                vis, hd = b.difference(cov), b.intersection(cov)
            else:
                vis, hd = b, None
            for l in lines(merged(vis)):
                if plen(l) > minlen:
                    out.append({"p": l, "w": p["w"]})
            if hidden and p["hid"] and hd is not None:
                for l in lines(merged(hd)):
                    if plen(l) > minlen:
                        out += [{"p": d, "w": hw} for d in dash(l, pat, phase=0.4)]
        return out + self.free


def fit(strokes, size=(300, 218), margin=16, rotate_ok=False):
    """Scale and centre strokes into the sheet."""
    pts = np.vstack([np.asarray(s["p"] if isinstance(s, dict) else s) for s in strokes])
    lo, hi = pts.min(0), pts.max(0)
    k = min((size[0] - 2 * margin) / (hi[0] - lo[0] + 1e-9), (size[1] - 2 * margin) / (hi[1] - lo[1] + 1e-9))
    off = np.array(size) / 2 - k * (lo + hi) / 2
    out = []
    for s in strokes:
        if isinstance(s, dict):
            out.append({**s, "p": np.asarray(s["p"]) * k + off})
        else:
            out.append(np.asarray(s) * k + off)
    return out
