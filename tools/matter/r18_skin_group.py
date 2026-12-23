"""Hides that hold each other. Several scraps (r17_skin_hide) solved together: a corner may be pinned to the sheet, left free, or tied to a corner of another hide; a tied knot is free itself and
settles where the pulls balance. Stiff pieces don't give.
    g = Group(size); g.stiff(area); g.hide(corners, ends, slack)    ends, one per corner: (x, y) pinned | 'a' tied to every other 'a' | None free | ('g', x, y) the side after this corner gathered there
    g.solve(); g.shapes()  -> areas, hides first, then the stiff ones"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import r18_lib as L8
from r17_skin_hide import *
T8 = "r18-skin"
class Group:
    def __init__(s, size=L.A2, step=8.): s.size, s.step, s.H, s.ends, s.slack, s.S, s.mid = size, step, [], [], [], [], []
    def stiff(s, a): s.S.append(a); return s
    def hide(s, c, ends, slack=.72, scrap=.55, step=None, slits=(), shift=(0, 0)):
        "c: corners about where they will be; the scrap is cut to `scrap` of that size, so it has to stretch."
        c = A(c, float); m = c.mean(0); r = (c - m) * scrap + m + A(shift, float); h = Hide(shapely.Polygon(r), [((A(a, float) - m) * scrap + m, (A(b, float) - m) * scrap + m) for a, b in slits], step or s.step, len(s.H) + 1); h.c = r; s.H.append(h); s.ends.append(ends); s.slack.append(slack); return s
    def solve(s, it=2200):
        off = np.r_[0, np.cumsum([len(h.X) for h in s.H])]; N = off[-1]; idx = np.arange(N); fix = {}; tie = {}; g = np.random.default_rng(4)
        for q, (h, e) in enumerate(zip(s.H, s.ends)):
            for i, t in enumerate(e):
                k = h.near(h.c[i]); j = off[q] + k
                if t is None: continue
                if isinstance(t, str): idx[j] = tie.setdefault(t, j); continue
                if t[0] == "g":
                    k2 = h.near(h.c[(i + 1) % len(e)]); v = np.arange(k, k2 + 1) if k <= k2 else np.r_[np.arange(k, h.nb), np.arange(0, k2 + 1)]; d = h.X[v[-1]] - h.X[v[0]]; d /= np.hypot(*d); m = A([-d[1], d[0]])
                    for z, w in enumerate(v):
                        if 0 < z < len(v) - 1 and z % 3 == 0: fix[off[q] + w] = A(t[1:], float) + d * (z / len(v) - .5) * 11 + m * g.normal() * 3.4
                    continue
                if t[0] == "n":
                    b = e[(i + 1) % len(e)]; b = A(b[1:] if isinstance(b[0], str) else b, float); a = A(t[1:], float); k2 = h.near(h.c[(i + 1) % len(e)]); v = np.arange(k, k2 + 1) if k <= k2 else np.r_[np.arange(k, h.nb), np.arange(0, k2 + 1)]
                    for z, w in enumerate(v): fix[off[q] + w] = a + (b - a) * z / (len(v) - 1)
                    continue
                fix[j] = A(t, float)
        X = np.vstack([h.X for h in s.H]); E = np.vstack([h.E + o for h, o in zip(s.H, off)]); sl = np.concatenate([np.full(len(h.E), k) for h, k in zip(s.H, s.slack)]); L0 = np.hypot(*(X[E[:, 0]] - X[E[:, 1]]).T) * sl; i, j = idx[E].T; x = X.copy(); k = A(list(fix)); F_ = A(list(fix.values())); fin = {}
        for a in list(fix):
            if idx[a] != a: fix[idx[a]] = fix[a]
        k = A(list(fix)); F_ = A(list(fix.values())); w = np.exp(-(np.hypot(*(X[:, None] - X[k][None]).transpose(2, 0, 1)) / 70.) ** 2) + 1e-7; x = x + (w[..., None] * (F_ - X[k])[None]).sum(1) / w.sum(1)[:, None]; v = np.zeros_like(x)
        for q in range(it):
            d = x[j] - x[i]; l = np.hypot(*d.T) + 1e-9; t = np.maximum(l - L0, 0) / l + .06 * np.minimum(l - L0, 0) / l; f = d * t[:, None]; G = np.stack([np.bincount(i, f[:, c], N) - np.bincount(j, f[:, c], N) for c in (0, 1)], 1); v = .93 * v + .09 * G; m_ = np.hypot(*v.T); v *= np.minimum(1, 14 / (m_ + 1e-9))[:, None]; x = x + v; x[k] = F_; v[k] = 0
        x = x[idx]; s.knots = {n: x[j] for n, j in tie.items()}
        for h, a, b in zip(s.H, off[:-1], off[1:]): h.x = x[a:b]; h.k = 1.
        for name, q, tn, z in s.mid:
            import shapely.affinity as F
            c = q.centroid; a = F.translate(F.rotate(F.scale(q, z, z, origin=c), tn, origin=c), s.knots[name][0] - c.x, s.knots[name][1] - c.y); s.S.append(a)
        s.mid = []; return s
    def toggle(s, name, shape, turn=0., size=1.):
        "A small stiff piece sitting on a knot once it has settled."
        s.mid.append((name, shape, turn, size)); return s
    def shapes(s): b = shapely.box(9, 9, s.size[0] - 9, s.size[1] - 9); return [h.shape().intersection(b) for h in s.H] + [a.intersection(b) for a in s.S]
def plains(fs, name, cols=3):
    "Layouts side by side, plain."
    from PIL import Image
    ims = []
    for f in fs:
        g = f(); g.solve(); im = Image.open(L8.plain(f"{name}-{f.__name__}", g.shapes(), T8, g.size)).convert("RGB"); im.thumbnail((560, 560)); ims.append(im)
    W, H_ = max(i.width for i in ims) + 10, max(i.height for i in ims) + 10; Z = Image.new("RGB", (cols * W, H_ * ((len(ims) + cols - 1) // cols)), "#888")
    for k, i in enumerate(ims): Z.paste(i, (k % cols * W, k // cols * H_))
    o = L8.OUT / T8 / "work" / f"{name}.png"; Z.save(o); return o
