"""probe C: a line is a chain of lobes. Each lobe is the near edge of something solid lying on one side of it, so it bulges
away from that side. Where two lobes meet, one is in front: its line runs on into the solid and dies, the other abuts it.
The solid side changes at an inflection, where nothing marks it. Lines then meet: a line entering another's solid side goes under
and surfaces at the first edge it crosses outward, whoever's edge that is."""
from edge_core import *
from ink import save
from shapely.geometry import LineString
from shapely.strtree import STRtree

ST = .6
def bump(rng, n, rough):
    """how the turning of a lobe is spread along it: flat stretches, one or two tight places."""
    u = np.linspace(0, 1, n); k = np.full(n, rng.uniform(.02, .5))
    for _ in range(rng.integers(1, 4)):
        c, w = rng.uniform(.03, .97), rng.choice([.012, .04, .12, .3]) * rng.uniform(.6, 1.4); k += rng.uniform(.3, 1) * np.exp(-((u - c) / w) ** 2) * .25 / w
    return k / k.sum()

def lobe(rng, p, h, side, ell, turn):
    """solid on `side` (+1 = left of travel, y down so left is -normal); turns toward the solid."""
    n = max(8, int(ell / ST)); k = bump(rng, n, 0) * turn * side
    a = h + np.cumsum(k) - k[0]
    return np.vstack([p, p + ST * np.cumsum(np.c_[np.cos(a), np.sin(a)], 0)]), a[-1]

def chain(rng, p, spine, length, ch):
    """returns list of dict(p, side) pieces, ordered; every piece's points run with travel."""
    p = np.array(p, float); side = rng.choice([-1, 1]); h = spine(0) - side * .5; out = []; s = 0; prev = None
    while s < length:
        ell = float(np.clip(np.exp(rng.normal(np.log(ch["ell"]), ch["spread"])), 5, length * .8))
        turn = np.clip(rng.gamma(2.2, ch["turn"] / 2.2), .15, 2.9)
        flip = rng.random() < ch["flip"]
        want = spine((s + ell / 2) / length)
        if prev is None: h = want - side * turn / 2
        elif flip:                        # quiet change of side: no corner, the curve just begins to lean the other way
            side = -side; h = prev["h"]
        else:                             # concave meeting: next lobe leaves outward
            h = want - side * turn / 2
            d = np.arctan2(np.sin(h - prev["h"]), np.cos(h - prev["h"])) * -side   # outward turn needed
            if d < .35: h = prev["h"] - side * rng.uniform(.5, 1.5)
            if d > 2.2: h = prev["h"] - side * 2.0
        q, h1 = lobe(rng, p, h, side, ell, turn)
        if prev is not None and not flip:
            if rng.random() < ch["front"]:       # previous is in front: runs on inside, curling
                t = min(prev["ell"], ell) * rng.uniform(.1, .7); e, _ = lobe(rng, prev["p"][-1], prev["h"], prev["side"], t, rng.uniform(.1, .9))
                prev["p"] = np.vstack([prev["p"], e[1:]])
            else:                                # next is in front: it began earlier, inside
                t = min(prev["ell"], ell) * rng.uniform(.1, .7); e, _ = lobe(rng, p, h + np.pi, -side, t, rng.uniform(.1, .9))
                q = np.vstack([e[1:][::-1], q])
        cur = dict(p=q, side=side, ell=ell, h=h1)
        if flip and prev is not None: prev["p"] = np.vstack([prev["p"], q[1:]]); prev["sides"] = np.r_[prev["sides"], np.full(len(q) - 1, side)]; prev.update(ell=ell, h=h1, side=side)
        else: cur["sides"] = np.full(len(q), side); out.append(cur); prev = cur
        if len(prev["sides"]) != len(prev["p"]):
            prev["sides"] = np.r_[prev["sides"], np.full(len(prev["p"]) - len(prev["sides"]), prev["side"])] if len(prev["p"]) > len(prev["sides"]) else prev["sides"][:len(prev["p"])]
        for o in out:
            if len(o["sides"]) < len(o["p"]): o["sides"] = np.r_[o["sides"], np.full(len(o["p"]) - len(o["sides"]), o["sides"][-1])]
        p = q[-1]; s += ell
    return out

class Ink:
    """drawn ink, each short segment remembering its solid side."""
    def __init__(s): s.a, s.b, s.side, s.id = [np.zeros((0, 2))] * 2 + [np.zeros(0)] * 2
    def add(s, p, side, i):
        if len(p) < 2: return
        s.a = np.vstack([s.a, p[:-1]]); s.b = np.vstack([s.b, p[1:]]); s.side = np.r_[s.side, side[:-1]]; s.id = np.r_[s.id, np.full(len(p) - 1, i)]
    def hit(s, u, v):
        """first ink crossed going u->v: (t, entering solid?, id)"""
        if not len(s.a): return None
        r = v - u; e = s.b - s.a; w = s.a - u; den = r[0] * e[:, 1] - r[1] * e[:, 0]
        with np.errstate(all="ignore"):
            t = (w[:, 0] * e[:, 1] - w[:, 1] * e[:, 0]) / den; q = (w[:, 0] * r[1] - w[:, 1] * r[0]) / den
        ok = np.nonzero((np.abs(den) > 1e-12) & (t > 0) & (t <= 1) & (q >= 0) & (q <= 1))[0]
        if not len(ok): return None
        k = ok[np.argmin(t[ok])]
        crossleft = (e[k, 0] * r[1] - e[k, 1] * r[0]) < 0        # y down: moving to the visual left of e
        return t[k], bool(crossleft == (s.side[k] > 0)), int(s.id[k])

def lay(ink, piece, i, under=False, skip=()):
    """walk the piece; stop at an edge met from outside, surface at an edge met from inside."""
    p, sd = piece["p"], piece["sides"]; out = []; cur = [] if under else [p[0]]; cs = [] if under else [sd[0]]; hid = under
    for k in range(len(p) - 1):
        u, v = p[k], p[k + 1]; h = ink.hit(u, v)
        if h and h[2] not in skip:
            x = u + h[0] * (v - u)
            if not hid and h[1]: cur.append(x); cs.append(sd[k]); out.append((np.array(cur), np.array(cs))); cur, cs = [], []; hid = True; continue
            if hid and not h[1]: cur, cs = [x], [sd[k]]; hid = False
        if not hid: cur.append(v); cs.append(sd[k + 1])
    if len(cur) > 1: out.append((np.array(cur), np.array(cs)))
    return out, hid

def spine(rng, h0, bend, wob):
    c = rng.normal(size=3); f = rng.uniform(.5, 2.2, 3); ph = rng.uniform(0, 6.28, 3)
    return lambda u: h0 + bend * (u - .5) + wob * float((c * np.sin(2 * np.pi * f * u + ph)).sum()) / 1.7

def make(seed, n=None, size=None, chs=None):
    rng = np.random.default_rng(seed); size = size or [(300, 218), (218, 300), (260, 260), (300, 150), (180, 300)][rng.integers(5)]
    S = max(size); C = np.array(size) / 2; n = n or rng.integers(2, 6); ink = Ink(); strokes = []
    for c in range(n):
        ch = dict(ell=rng.choice([14, 35, 80, 150]), spread=rng.uniform(.3, 1.1), turn=rng.choice([.5, 1.0, 1.7]), flip=rng.uniform(.1, .45), front=rng.choice([.15, .5, .85]))
        L = S * rng.uniform(.8, 2.0) if c else S * rng.uniform(1.5, 2.4); h0 = rng.uniform(0, 2 * np.pi)
        sp = spine(rng, h0, rng.normal() * 2.2, rng.uniform(.2, .9))
        pcs = chain(rng, (0, 0), sp, L, ch); allp = np.vstack([q["p"] for q in pcs])
        aim = C + rng.normal(size=2) * np.array(size) * .16; off = aim - (allp.min(0) + allp.max(0)) / 2
        hid = False
        own = Ink()
        for k, q in enumerate(pcs):
            q["p"] = q["p"] + off
            segs, hid = lay(ink, q, c, under=hid)
            for g, sd in segs:
                if len(g) > 3: strokes.append(g); own.add(g, sd, c)
        ink.a = np.vstack([ink.a, own.a]); ink.b = np.vstack([ink.b, own.b]); ink.side = np.r_[ink.side, own.side]; ink.id = np.r_[ink.id, own.id]
    return size, strokes

if __name__ == "__main__":
    tag = sys.argv[1]
    for seed in map(int, sys.argv[2:]):
        size, st = make(seed); save("edge", f"{tag}-{seed}", [simplify(s, .03) for s in st], size, seed, {}, pen=.6); print(seed, size, len(st))
