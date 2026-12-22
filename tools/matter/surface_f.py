"""Surface, sixth probes (f1 as maker): folded, written, opened, again and again on the clean paper only, until the sheet is full."""
from surface_e import *
from scipy.ndimage import distance_transform_edt, binary_dilation, map_coordinates


def folds(r, W, H, pleats=3, wide=(10, 40), halves=1, lean=None, spread=np.pi):
    """A packet. lean/spread: the direction the folds share and how far they stray from it (spread pi = any direction)."""
    S = leaves(W, H); lean = r.uniform(0, np.pi) if lean is None else lean
    for z in range(halves + pleats):
        V = np.vstack([q[0] for q in S]); a = lean + r.uniform(-spread, spread) / 2 + np.pi * r.integers(2); n = A([np.cos(a), np.sin(a)]); u = V @ n; c = u.min() + np.ptp(u) * r.uniform(.22, .78)
        S = fold(S, n, u.min() + np.ptp(u) * r.uniform(.2, .45)) if z < halves else pleat(S, n, c, r.uniform(*wide))
    return S


class Packet:
    """The folded sheet seen from above: which leaf is on top at each place, how far the nearest fold or edge is, and the way back to the open sheet."""
    def __init__(self, S, k=6):
        self.S, self.k = S, k; V = np.vstack([q[0] for q in S]); self.lo = V.min(0) - 1; self.hi = V.max(0) + 1; im = Image.new("I", tuple(int(v) for v in (self.hi - self.lo) * k + 2), -1); d = ImageDraw.Draw(im)
        for i, (P, *_) in enumerate(S): d.polygon([tuple(v) for v in (P - self.lo) * k], fill=i)
        self.a = np.asarray(im); a = self.a; e = np.zeros(a.shape, bool); e[:, 1:] |= a[:, 1:] != a[:, :-1]; e[1:] |= a[1:] != a[:-1]; e |= a < 0; self.dist = distance_transform_edt(~e) / k
        self.M = A([q[1] for q in S]); self.t = A([q[2] for q in S]); self.up = A([q[3] for q in S])
    def leaf(self, p):
        g = ((np.atleast_2d(p) - self.lo) * self.k).astype(int); ok = (g[:, 0] >= 0) & (g[:, 1] >= 0) & (g[:, 0] < self.a.shape[1]) & (g[:, 1] < self.a.shape[0]); x = np.clip(g[:, 0], 0, self.a.shape[1] - 1); y = np.clip(g[:, 1], 0, self.a.shape[0] - 1)
        return np.where(ok, self.a[y, x], -1), self.dist[y, x]
    def open(self, p):
        """Packet points -> (open-sheet points, leaf, distance to the nearest fold); leaf -1 where there is no paper."""
        p = np.atleast_2d(p); i, d = self.leaf(p); j = np.maximum(i, 0); return np.einsum("nij,nj->ni", self.M[j], p) + self.t[j], i, d
    def faces(self, W, H, k=4):
        """On the open sheet: where the front was on top of the packet, and where the back was."""
        y, x = np.nonzero(self.a >= 0); i = self.a[y, x]; p = A([x + .5, y + .5]).T / self.k + self.lo; o = np.einsum("nij,nj->ni", self.M[i], p) + self.t[i]; f = np.zeros((2, int(H * k) + 2, int(W * k) + 2), bool)
        g = np.clip((o * k).astype(int), 0, [int(W * k) + 1, int(H * k) + 1]); f[np.where(self.up[i], 0, 1), g[:, 1], g[:, 0]] = True; return binary_dilation(f[0], iterations=1), binary_dilation(f[1], iterations=1)


def crowd_rows(seed, pk, mark=3., gap=3.3, squeeze=.75, mass=5., late=3., field=None, join=0., every=1., act=None):
    """Rows of the crowd across the packet. With `field` (a function of open-sheet position) and join > 0, a mark takes part of its width
    from where it lies on the OPEN sheet, so that seams written on different foldings can meet."""
    r = rg(seed + 50); w, h = pk.hi - pk.lo; n = int(w / mark) + 2; m = int(h / gap); U = crowd(seed, n, m, every); act = invent(r, 3) if act is None else act; out = []
    for j in range(m):
        y = pk.lo[1] + 2 + j * gap; x = pk.lo[0]; P = []; i = 0
        while x < pk.hi[0] and i < 4 * n:
            g = U[j, i % n]
            if field is not None and join > 0:
                o, l, _ = pk.open(A([[x + mark / 2, y]]))
                if l[0] >= 0: g = (1 - join) * g + join * field(o)[0]
            wi = mark * np.exp(squeeze * g) * .93; P.append(act * [wi, gap * .85] + [x, 0]); x += wi; i += 1
        out.append(wrist(np.vstack(P), mass, late, .7) + [0, y])
    return out


def sheet_field(seed, W, H, mark=3., gap=3.3, every=1.):
    """One crowd lying over the whole open sheet, as a field: what the seams would be if the sheet had never been folded."""
    n = int(W / mark) + 2; m = int(H / gap) + 2; U = crowd(seed, n, m, every); return lambda o: map_coordinates(U, [np.clip(o[:, 1] / gap, 0, m - 1), np.clip(o[:, 0] / mark, 0, n - 1)], order=1)


def lay(pk, strokes, r, lift=0., grain=1.6):
    """What the strokes leave on the open sheet: (piece, face up?). lift = mm from a fold over which the pen loses the paper, unevenly."""
    out = []; un = nz(int(r.integers(1 << 30)), 4, 3.) if lift > 0 else None; w, h = pk.hi - pk.lo
    for p in strokes:
        p = res(p, .15); o, i, d = pk.open(p)
        if lift > 0: pr = np.clip(d / (lift * np.clip(.5 + 1.4 * un((p[:, 0] - pk.lo[0]) / w, (p[:, 1] - pk.lo[1]) / h), 0.02, 2.)), 0, 1.01)
        for l, idx in pieces(np.arange(len(p)), i):
            if l < 0 or len(idx) < 3: continue
            out += [(q, pk.up[l]) for q in (dashes(o[idx], pr[idx], r, grain, .15) if lift > 0 else [o[idx]])]
    return out


def clean(q, mask, k=4):
    g = (q * k).astype(int); g = np.clip(g, 0, [mask.shape[1] - 1, mask.shape[0] - 1]); return [z for on, z in pieces(q, mask[g[:, 1], g[:, 0]]) if not on and len(z) > 2]


def refolded(seed, times=6, resist=True, write="crowd", pleats=(1, 5), halves=(0, 1), wide=(10, 45), lean=None, spread=np.pi, lift=0., join=0., back=None, mark=3., gap=3.3, grow=0., squeeze=.75,
             size=(218, 300), upto=None, one_act=True, wk=None):
    """Folded, written, opened; folded another way, written again on the clean paper only; `times` over. One pen. back = colour for what fell on
    the back of the paper (None: not shown). grow = each later writing has larger marks. upto = stop after this many (same sheet, earlier state)."""
    W, H = size; out = []; front = np.zeros((int(H * 4) + 2, int(W * 4) + 2), bool); rear = front.copy(); G = sheet_field(seed + 900, W, H, mark, gap) if join > 0 else None; wk = dict(wk or {})
    if one_act and write == 'crowd': wk.setdefault('act', invent(rg(seed + 50), 3))
    for i in range(times if upto is None else min(times, upto)):
        r = rg([seed, i]); S = folds(r, W, H, int(r.integers(pleats[0], pleats[1] + 1)), wide, int(r.integers(halves[0], halves[1] + 1)), lean, spread); pk = Packet(S); s = 1 + grow * i; w, h = pk.hi - pk.lo
        if write == "crowd": L = crowd_rows(seed + 31 * i, pk, mark * s, gap * s, squeeze, field=G, join=join, **wk)
        elif write == "until": L = [p + pk.lo for p in strokes_until(seed + 31 * i, w, h, **{**dict(bend=.012), **wk})[0] if p is not None and len(p) > 1]
        else: L = [p + pk.lo for p in strokes_after(seed + 31 * i, w, h, **wk)[0] if p is not None and len(p) > 1]
        f, b = pk.faces(W, H)
        for q, up in lay(pk, L, r, lift):
            if not up and back is None: continue
            for z in (clean(q, front if up else rear) if resist else [q]): out.append(dict(p=z, c=INK if up else back))
        front |= f; rear |= b
    print("   clean left", round(1 - front.mean(), 3)); return out, (W, H)


# ---- written flat, then folded while the ink was wet
def blotted(seed, n_folds=2, wet=.55, mark=3., gap=3.3, size=(218, 300)):
    """The crowd, edge to edge. Then the sheet is folded while wet, and each side leaves a broken mirror of itself on the other."""
    r = rg(seed); W, H = size; L, _ = crowded(seed, n=int((W - 12) / mark), gap=gap, size=size); out = [dict(p=p) for p in L]; base = [res(p, .2) for p in L]; f = nz(seed + 3, 5, 4.)
    for z in range(n_folds):
        a = r.uniform(0, np.pi); n = A([np.cos(a), np.sin(a)]); c = A([W, H]) / 2 @ n + r.uniform(-.25, .25) * min(W, H); un = nz(seed + 11 * z, 5, 5.)
        for p in base:
            q = p - 2 * ((p @ n) - c)[:, None] * n; ok = (q[:, 0] > 6) & (q[:, 0] < W - 6) & (q[:, 1] > 9) & (q[:, 1] < H - 6); pr = np.clip(wet * (.2 + 1.5 * un(q[:, 0] / W, q[:, 1] / H)) * np.exp(-abs(q @ n - c) / 90.), 0, 1) * ok
            out += [dict(p=d, w=.24) for d in dashes(q, pr, r, 1.1, .2)]
    return out, (W, H)


if __name__ == "__main__":
    import sys
    P = dict(
        h01_full_1=(refolded, 1, dict(times=10, upto=1)), g02_full_2=(refolded, 1, dict(times=10, upto=2)), g03_full_4=(refolded, 1, dict(times=10, upto=4)), g04_full_8=(refolded, 1, dict(times=10, upto=8)),
        g05_full_10=(refolded, 2, dict(times=10)), g06_full_10=(refolded, 3, dict(times=10)),
        g07_over_3=(refolded, 4, dict(times=3, resist=False)),
        g08_one_fold=(refolded, 5, dict(times=1, pleats=(0, 0), halves=(1, 1), back=RED)),
        g09_forty_narrow=(refolded, 6, dict(times=1, pleats=(40, 40), halves=(0, 0), wide=(2, 7), spread=.25, back=RED)),
        g10_forty_full=(refolded, 6, dict(times=6, pleats=(25, 40), halves=(0, 0), wide=(2, 7), spread=.25)),
        g11_lift=(refolded, 7, dict(times=1, lift=14., back=RED)),
        g12_lift_full=(refolded, 8, dict(times=8, lift=10.)),
        g13_joined=(refolded, 9, dict(times=8, join=.65)),
        g14_joined_hard=(refolded, 9, dict(times=8, join=1.)),
        g15_joined_back=(refolded, 10, dict(times=3, join=.7, back=RED)),
        g16_grown=(refolded, 11, dict(times=7, grow=.22)),
        g17_blotted=(blotted, 1, {}), g18_blotted_3=(blotted, 2, dict(n_folds=3, wet=.8)),
        g19_until_full=(refolded, 12, dict(times=8, write="until")),
        g20_tied=(tied, 11, dict(gap=14., w=9., rope=80.)), g21_tied=(tied, 12, dict(gap=14., w=9., rope=62.)), g22_tied=(tied, 13, dict(gap=14., w=9., rope=48.)), g23_tied=(tied, 14, dict(gap=14., w=9., rope=36.)), g24_tied=(tied, 15, dict(gap=14., w=9., rope=24.)),
    )
    for n, (f, s, k) in P.items():
        if len(sys.argv) < 2 or n[:3] in sys.argv[1:]: gof(f, n, s, **k)
