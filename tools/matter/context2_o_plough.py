"""context2, Opus, round 2: nothing is lost. A body comes down on a finish; what stood there is pushed out to its shore
and heaped. Where the way out leaps from one shore to the other, the line is pulled straight across the empty body."""
from context2_o_lib import *
from pathlib import Path
W, H = 300, 218
ST = .2


def body(gen, seed, box, close=3., one=True, **k):
    """The solid that a drawing of another generator would be, as a mask on a fine grid."""
    S = C.fit([p for p in F.raw(gen, seed, **k)[0]], box); m = region_of(S, (W, H), close, step=ST)
    if one:
        l, n = label(m)
        if n > 1: m = l == 1 + int(np.argmax(np.bincount(l.ravel())[1:]))
    return m


def shifted(m, dx, dy):
    i, j = int(round(dy / ST)), int(round(dx / ST)); o = np.zeros_like(m); h, w = m.shape
    o[max(0, i):min(h, h + i), max(0, j):min(w, w + j)] = m[max(0, -i):min(h, h - i), max(0, -j):min(w, w - j)]; return o


def push(p, q, u, c, mode, reach):
    """u: distance to the shore, negative inside; q the nearest shore point. Gives where the point goes."""
    d = np.abs(u); n = np.where(u[:, None] < 0, q - p, p - q) / np.maximum(d, 1e-6)[:, None]
    if mode == "plough": v = c * np.logaddexp(0, u / c)                      # order kept: those inside crowd against the shore, those outside give way
    elif mode == "evict": v = np.where(u < 0, c * (1 - np.exp(u / c)), u)     # those inside are thrown out over those outside, never further than c
    else: v = np.abs(u)                                                       # turned out like a pocket: as far out as it was in
    return q + n * v[:, None], np.abs(v - u) > .01


def fall(S, m, c=6., mode="plough", step=.35, leap=None, calm=False):
    """One body comes down on everything that is there, earlier leaps included."""
    din, (iy, ix) = edt(m, return_indices=True); dout, (oy, ox) = edt(~m, return_indices=True); out = []
    for p in S:
        p = res(p, step)
        i = np.rint(p / ST).astype(int); x = np.clip(i[:, 0], 0, m.shape[1] - 1); y = np.clip(i[:, 1], 0, m.shape[0] - 1); ins = m[y, x]
        q = np.where(ins[:, None], np.c_[ix[y, x], iy[y, x]], np.c_[ox[y, x], oy[y, x]]) * ST; d = np.hypot(*(p - q).T); u = np.where(ins, -d, d)
        z, mv = push(p, q, u, c, mode, None); far = (u > 5 * c) | ~np.isfinite(z).all(1); z = np.where(far[:, None], p, z)
        # the grid is coarse: smooth what moved, but not across a leap
        g = np.hypot(*np.diff(z, axis=0).T); cut = np.flatnonzero(g > (leap or 5.)) + 1; parts = [gf(k, 1.2, axis=0, mode="nearest") if len(k) > 4 else k for k in np.split(z, cut)]
        if not calm:                                       # only what was moved is smoothed; with calm, every fall settles the whole sheet a little
            w = gf(mv.astype(float), 2, mode="nearest")[:, None]; ks = np.split(z, cut); ws = np.split(w, cut); parts = [a * (1 - b) + c * b for a, b, c in zip(ks, ws, parts)]
        if leap: out += [k for k in parts if len(k) > 1]
        else: out.append(np.vstack(parts))
    return out


def silt(s, turn=None, **k):
    """Stitched rows, the calm ones first of all; k goes to the generator (its own `size` too)."""
    P, _, sz = F.raw("fill_silt", s, **{**dict(settle=0, dropped=0, second="no"), **k})
    if sz[0] < sz[1]: P = [np.c_[p[:, 1], sz[0] - p[:, 0]] for p in P]
    return [res(p, .3) for p in C.fit(P, (6, 6, W - 6, H - 6), True) if F.length(p) > 1]


class Body:
    """A solid with its way out worked out once: for every spot near it, the nearest shore and how deep it is."""
    def __init__(s, m, pad=40.):
        ys, xs = np.nonzero(m); s.at = A([xs.min(), ys.min()]) * ST; k = int(pad / ST)
        g = np.pad(m[ys.min():ys.max() + 1, xs.min():xs.max() + 1], k); s.o = s.at - k * ST; s.size = A([np.ptp(xs), np.ptp(ys)]) * ST
        din, (iy, ix) = edt(g, return_indices=True); dout, (oy, ox) = edt(~g, return_indices=True)
        s.q = np.where(g[..., None], np.stack([ix, iy], -1), np.stack([ox, oy], -1)).astype(np.float32) * ST; s.m = g

    def fall(s, S, d=(0, 0), c=6., mode="plough", step=.4, calm=False, most=4000):
        """It comes down, moved by d. What is hit goes to the shore; a line that would only jump over and straight back stays."""
        o = s.o + A(d, float); lo, hi = o, o + A(s.m.shape[::-1]) * ST - 2 * ST; out = []
        for p in S:
            if (p.max(0) < lo).any() or (p.min(0) > hi).any(): out.append(p); continue
            p = res(p, step); near = ((p > lo) & (p < hi)).all(1); z = p.copy(); mv = np.zeros(len(p))
            if near.any():
                a = p[near]; i = np.rint((a - o) / ST).astype(int); ins = s.m[i[:, 1], i[:, 0]]; q = s.q[i[:, 1], i[:, 0]] + o; dd = np.hypot(*(a - q).T); u = np.where(ins, -dd, dd)
                v, _ = push(a, q, u, c, mode, None); f = u < 5 * c; z[near] = np.where(f[:, None], v, a); mv[near] = np.where(f, np.clip(np.abs(np.hypot(*(z[near] - a).T)) * 3, 0, 1), 0)
            elif not calm: out.append(p); continue
            cut = np.flatnonzero(np.hypot(*np.diff(z, axis=0).T) > 4.) + 1; ks = np.split(z, cut); ws = np.split(mv, cut); keep = [0]
            for j in range(1, len(ks)):                    # over and back within a few mm of thread: not worth the trip
                if j < len(ks) - 1 and len(ks[j]) * step < 3.5 and np.hypot(*(ks[j + 1][0] - ks[keep[-1]][-1])) < 3.5: continue
                keep.append(j)
            parts = []
            for j in keep:
                k = ks[j]
                if len(k) > 4: w = 1. if calm else gf(ws[j], 2, mode="nearest")[:, None]; k = k * (1 - w) + gf(k, 1.2, axis=0, mode="nearest") * w
                parts.append(k)
            z = np.vstack(parts); n = int(C.arc(z)[-1] / step); out.append(res(z, step) if n < 60000 else z)
        return out

    def drag(s, S, path, c=5., mode="plough", calm=False, gap=2.):
        path = res(A(path, float), gap)
        for d in path - path[0]: S = s.fall(S, d, c, mode, calm=calm)
        return S


# ---------------------------------------------------------------- for the shared generator
_pool = []


def solid(r, long):
    """One of the frozen outlines (context2_o_bodies.py), `long` mm, turned anyhow, perhaps mirrored."""
    from skimage.draw import polygon
    if not _pool: z = np.load(Path(__file__).parent / "context2_o_bodies.npz"); _pool.extend(np.split(z["q"], np.cumsum(z["n"])[:-1]))
    q = _pool[int(r.integers(len(_pool)))] * [long * r.choice([-1, 1]), long]; a = r.uniform(0, 2 * np.pi); q = q @ A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    q = (q - q.min(0)) / ST + 4; h = np.ceil(q.max(0)).astype(int) + 5; m = np.zeros((h[1], h[0]), bool); m[polygon(q[:, 1], q[:, 0], m.shape)] = True; return m


def falls(S, seed, size, n=6, c=7., mode="plough", big=.42, gather=.7, step=.45, spare=0., cap=1.7):
    """n bodies come down on S one after another. size: of the sheet S covers. big: length of the largest, as a share of the short side.
    gather: 0 anywhere, 1 always against the last one. spare: margin (mm) kept free of body centres. cap: how much longer one fall may make a row."""
    r = rg([seed, 1896]); short = min(size); at = A(size) * r.uniform(.32, .68, 2); done = []
    for k in range(n):
        long = short * big * (1. if k == 0 else r.uniform(.35, 1.)); b = Body(solid(r, long)); half = b.size / 2
        if k and r.random() < gather:
            j = done[int(r.integers(max(0, len(done) - 3), len(done)))]; a = r.uniform(0, 2 * np.pi); at = j[0] + (j[1] + half) * r.uniform(.45, .8) * A([np.cos(a), np.sin(a)])
        elif k: at = A([r.uniform(spare, size[0] - spare), r.uniform(spare, size[1] - spare)])
        at = np.clip(at, spare, A(size) - spare); done.append((at, half)); d = at - half - b.at
        new = b.fall(S, d, c, mode, step)
        S = [short_of(q, p, cap) for p, q in zip(S, new)]
    return S


def short_of(q, p, cap):
    """A jammed row would multiply its thread; leave out its shortest trips over and back until it is long, not endless."""
    L = C.arc(p)[-1]
    for lim in (6., 12., 25., 50.):
        if C.arc(q)[-1] <= max(cap * L, L + 160): break
        d = np.hypot(*np.diff(q, axis=0).T); i = 0; keep = [0]; t = cKDTree(q); s = C.arc(q)
        while i < len(q) - 1:
            near = [j for j in t.query_ball_point(q[i], 1.2) if i < j and 3. < s[j] - s[i] < lim]; i = max(near) if near else i + 1; keep.append(i)
        q = q[keep]
    return q
