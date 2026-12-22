"""Round 12: slits (colour seen through black) and errands (pens that share their roads). Built on r11 layers q03 and pen q05/q09."""
import sys
from r11_pen_errands import *
from r11_layers_lib import noise, trim
from between import nibs
T = "r12"; WORK = OUT / T / "work"
def out(name, strokes, size, why, final):
    t = ink_time(strokes); print(name, len(strokes), t, flush=True)
    if final: save(name, strokes, size, params=dict(why=why, ink=t), thread=T)
    else: draw(strokes, size, 1500).save(WORK / f"{name}.jpg", quality=88)
def run(space):
    "python r12_x.py [save] a01 a02 ..."
    a = sys.argv[1:]; final = "save" in a
    for k, f in list(space.items()):
        if k[:3] in a and callable(f):
            t0 = time.time(); s, size = f(); out(k.replace("_", "-"), s, size, f.__doc__, final); print(round(time.time() - t0, 1), "s", flush=True)
# ---- slits
def rows_of(W, H, p, bend=None, m=20., d=1.5):
    "Parallel centre lines p apart, moved by bend(xy)."
    x = np.arange(-m, W + m, d); o = []
    for y in np.arange(-m, H + m, p):
        q = np.c_[x, np.full(len(x), y)]; o.append(q + bend(q) if bend else q)
    return o
def rings_of(c, r0, r1, p, bend=None, d=1.5):
    o = []
    for r in np.arange(r0, r1, p):
        t = np.linspace(0, 2 * np.pi, max(24, int(2 * np.pi * r / d))); q = np.c_[c[0] + r * np.cos(t), c[1] + r * np.sin(t)]; o.append(q + bend(q) if bend else q)
    return o
def shift(q, a):
    "A line moved sideways by a mm."
    t = np.gradient(q, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; return q + np.c_[-t[:, 1], t[:, 0]] * np.reshape(a, (-1, 1))
def black(rows, p, slit, nib=.8):
    "The dark between the slits, in passes of one pen. slit(xy) in mm: 0 closes it, p leaves bare paper."
    o = []
    for q in rows:
        s = slit(q) if callable(slit) else np.full(len(q), float(slit)); w = np.clip(p - s, 0, None); k = max(1, int(np.ceil(w.max() / (nib * .92))))
        for i in range(k):
            f = 0. if k == 1 else i / (k - 1) - .5; a = f * np.clip(w - nib, 0, None); on = w > nib * (.25 + .92 * min(i, k - 1 - i) * 2 * .5) if k > 1 else w > nib * .3
            z = shift(q, a); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); o += [dict(p=z[x:y], w=nib, c=INK) for x, y in zip(e[::2], e[1::2]) if y - x > 2]
    return o
def glow(rows, p, slit, inks, nib=.4, seed=0, dash=5.):
    """Colour only where it will be seen: thin lines inside each slit. inks: [(colour, density(xy) 0..1)]. Edges fade by breaking into dashes."""
    r = np.random.default_rng(seed); o = []
    for q0 in rows:
        q = shift(q0, p / 2); s = np.clip(slit(q0) if callable(slit) else np.full(len(q0), float(slit)), 0, p); k = max(1, int(np.ceil(s.max() / (nib * 1.05)))); L = arc(q)
        for c, dens in inks:
            v = dens(q)
            for i in range(k):
                a = (0. if k == 1 else (i / (k - 1) - .5)) * np.clip(s - nib, 0, None); cell = np.floor(L / dash + r.random()).astype(int); u = r.random(cell.max() + 2)[cell]; on = (v > u * .92 + .06) & (s > nib * .5 * (abs(i - (k - 1) / 2) * 2))
                z = shift(q, a) if k > 1 else q; e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); o += [dict(p=z[x:y], w=nib, c=c) for x, y in zip(e[::2], e[1::2]) if y - x > 2]
    return o
def near(h, wide, soft):
    "Density around a hand: 1 up to `wide` mm, gone `soft` mm later."
    w = Wire(h); return lambda q: ease(1 - (w.near(q)[0] - wide) / soft)
# ---- errands
def crowd(places, W, H, metres, pens, seed=0, cell=3., easy=.75, takes=7., refuse=.6, others=.12, rough=.5, room=22., reach=260., M=60., wander=14., ground=None, secs=100):
    """Several pens run errands over the same paper. All of them like any trodden way, but each minds chiefly the ink of its OWN colour, so they run through each other.
    pens: [(colour, share(t), member(i))]. others: how much a pen minds the other colours. ground(xy): extra cost, 1 = plain paper. Returns strokes (colour, t, line)."""
    r = np.random.default_rng(seed); nx, ny = int((W + 2 * M) / cell), int((H + 2 * M) / cell); Y, X = np.mgrid[:ny, :nx]; X, Y = (X + .5) * cell - M, (Y + .5) * cell - M
    hill = sum(nd.gaussian_filter(r.normal(size=(ny, nx)), z) * z for z in (6, 14)); hill = np.exp(rough * hill / hill.std() * .5)
    if ground: hill = hill * ground(np.c_[X.ravel(), Y.ravel()]).reshape(ny, nx)
    wear = np.zeros((len(pens), ny, nx)); pl = A(places, float); mem = [[i for i in range(len(pl)) if m(i)] for _, _, m in pens]; at = [int(r.choice(m)) for m in mem]; here = [pl[i].copy() for i in at]; L = 0.; t0 = time.time(); legs = []
    ix = lambda q: (int(np.clip((q[1] + M) / cell, 0, ny - 1)), int(np.clip((q[0] + M) / cell, 0, nx - 1)))
    while L < metres * 1000 and time.time() - t0 < secs:
        t = L / (metres * 1000); sh = np.clip([s(t) for _, s, _ in pens], 0, None); k = int(r.choice(len(pens), p=sh / sh.sum())); op = [i for i in mem[k] if i != at[k]]
        d = A([np.exp(-np.hypot(*(pl[i] - here[k])) / reach) for i in op]); to = op[r.choice(len(op), p=d / d.sum())]; a = r.uniform(0, 7); end = pl[to] + room * np.sqrt(r.random()) * A([np.cos(a), np.sin(a)])
        own = nd.gaussian_filter(wear[k], .7); al = nd.gaussian_filter(wear.sum(0), .7); load = own + others * (al - own); cost = hill * (1 - easy * np.clip(al / (takes * .5), 0, 1)) + refuse * np.clip(load - takes, 0, None)
        q = res((way(cost, ix(here[k]), ix(end), OFF, cost.min())[:, ::-1] + .5) * cell - M, 1.); n = len(q)
        if n < 6: at[k] = to; continue
        z = min(9, n / 8); q = np.c_[nd.gaussian_filter1d(q[:, 0], z, mode="nearest"), nd.gaussian_filter1d(q[:, 1], z, mode="nearest")]; f = np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / 12.)
        q = shift(q, f * (r.normal(0, .9) + wander * nd.gaussian_filter1d(r.normal(0, 1, n), 40, mode="nearest"))); h0 = (here[k] - q[0]) * np.clip(1 - np.arange(n) / 40., 0, 1)[:, None] ** 2; h1 = (end - q[-1]) * np.clip(1 - np.arange(n)[::-1] / 40., 0, 1)[:, None] ** 2; q = q + h0 + h1
        q = np.c_[nd.gaussian_filter1d(q[:, 0], 5, mode="nearest"), nd.gaussian_filter1d(q[:, 1], 5, mode="nearest")]
        lay = np.zeros((ny, nx)); c = np.clip(((res(q, 1.) + M) / cell).astype(int), 0, [nx - 1, ny - 1]); lay[c[:, 1], c[:, 0]] = 1; wear[k] += lay; legs.append((pens[k][0], t, q)); L += arc(q)[-1]; here[k] = q[-1]; at[k] = to
    print("legs", len(legs), "metres", round(L / 1000), "most passes", wear.sum(0).max(), "one colour", wear.max()); return legs
def strokes(legs, w=.5): return [dict(p=res(q, 1.), w=w, c=c) for c, t, q in legs]
def scatter(W, H, n, gap, seed, m=0.):
    r = np.random.default_rng(seed); o = []
    for q in np.c_[r.uniform(-m, W + m, 4000), r.uniform(-m, H + m, 4000)]:
        if len(o) < n and all(np.hypot(*(q - k)) > gap for k in o): o.append(q)
    return A(o)
