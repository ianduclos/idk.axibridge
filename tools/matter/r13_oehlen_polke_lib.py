"""Matter r13, oehlen-polke. Instruments that give an error a cause.
copier     the original moves while it is being read; one line may be read never, once or several times
Everything returns plain strokes for between.save."""
import sys, time, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from between import *
import between as B
from skimage import measure
T = "r13-oehlen-polke"; WORK = B.OUT / T / "work"; CORP = B.ROOT / ".local/gesture/corpus"
def arc(p): return np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
def look(name, strokes, size, box=None, px=1500):
    if box:
        o = A(box[:2], float); hi = o + box[2:]; s = []
        for q in strokes: s += keep([{**q, "p": q["p"]}], lambda p: ((p > o - 2) & (p < hi + 2)).all(1), 0)
        strokes = [{**q, "p": q["p"] - o} for q in s]; size = box[2:]
    draw(strokes, size, px).save(WORK / f"{name}.jpg", quality=88)
def out(name, strokes, size, why, final=False, crop=None, **k):
    t = ink_time(strokes); print(name, len(strokes), t, "most layers", round(layers(strokes, size), 1), flush=True)
    if final: save(name, strokes, size, params=dict(why=why, ink=t, **k), thread=T, px=5000)
    else: look(name, strokes, size)
    if crop: look(name + "-crop", strokes, size, crop)
def layers(strokes, size, cell=2.):
    "99.8th percentile of ink layers per cell (paper takes about five)."
    n = (int(size[1] / cell) + 1, int(size[0] / cell) + 1); a = np.zeros(n)
    for s in strokes:
        p = res(s["p"], .5)
        if len(p) < 2: continue
        i = (p / cell).astype(int); ok = (i >= 0).all(1) & (i[:, 0] < n[1]) & (i[:, 1] < n[0]); np.add.at(a, (i[ok, 1], i[ok, 0]), .5 * s["w"] / cell ** 2)
    return float(np.percentile(a, 99.8))
def run(space):
    a = sys.argv[1:]; final = "save" in a
    for k, f in list(space.items()):
        if k[:3] in a and callable(f):
            t0 = time.time(); r = f(); s, size, crop = r if len(r) == 3 else (*r, None); out(k.replace("_", "-"), s, size, f.__doc__, final, crop); print(round(time.time() - t0, 1), "s", flush=True)
def clip(strokes, W, H, m=0.): return keep([{**s, "p": res(s["p"], 1.)} if len(s["p"]) < 40 else s for s in strokes], lambda p: (p[:, 0] > m) & (p[:, 0] < W - m) & (p[:, 1] > m) & (p[:, 1] < H - m), .5)
def photo(rel, n=900, box=None):
    Image.MAX_IMAGE_PIXELS = None; im = Image.open(CORP / rel); im.draft("L", (n * 2, n * 2)); im = im.convert("L")
    if box: w, h = im.size; im = im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))
    im.thumbnail((n, n), Image.LANCZOS); return np.asarray(im, float) / 255

# ---- 1. the copier
def copier(lines, H, move, c0=(0., 0.), dy=.5, du=.5):
    """A bar reads the glass from y=0 to y=H, row by row. move(y) -> (dx, dy, turn) of the original while row y is read (turn about c0).
    A point s of the original is printed at every row y that meets it: (R(y)(s-c0)+c0+d(y)).y = y. For a line that is a level curve in the plane (place on the line, row),
    so births of doubles, losses and smears come out exact. Returns lists of points; keeps nothing it did not read."""
    Y = np.arange(0, H + dy, dy); mx, my, a = (np.broadcast_to(A(v, float), Y.shape) for v in move(Y)); c, s = np.cos(a), np.sin(a); c0 = A(c0, float); o = []
    for p in lines:
        p = res(p, du)
        if len(p) < 3: continue
        v = p - c0; g = v[:, :1] * s + v[:, 1:] * c + c0[1] + my - Y          # (place, row)
        for q in measure.find_contours(g, 0.):
            u, w = q.T; x = np.interp(u, np.arange(len(p)), v[:, 0]); y = np.interp(u, np.arange(len(p)), v[:, 1]); cc, ss, m = (np.interp(w, np.arange(len(Y)), z) for z in (c, s, mx))
            z = np.c_[x * cc - y * ss + c0[0] + m, w * dy]
            if len(z) > 2: o.append(z)
    return o
def link(lines, tol=.02):
    "Join lines whose ends meet, so that a line cut for the copier is one stroke again."
    key = lambda q: (round(q[0] / tol), round(q[1] / tol)); ends = {}; L = list(lines)
    for i, p in enumerate(L):
        for e in (0, -1): ends.setdefault(key(p[e]), []).append(i)
    used = set(); o = []
    for i in range(len(L)):
        if i in used: continue
        used.add(i); p = L[i]
        for turn_ in (0, 1):
            while True:
                n = [j for j in ends.get(key(p[-1]), []) if j not in used]
                if len(n) != 1: break
                used.add(n[0]); q = L[n[0]]; q = q if key(q[0]) == key(p[-1]) else q[::-1]; p = np.vstack([p, q[1:]])
            p = p[::-1]
        o.append(p)
    return o
def copied(strokes, H, move, c0=(0., 0.), dy=.5, du=.5, piece=400):
    "The copier for whole drawings: long lines are read in pieces and joined again; each stroke keeps its pen."
    o = []
    for s in strokes:
        p = res(s["p"], du); q = []
        for a in range(0, max(1, len(p) - 1), piece): q += copier([p[a:a + piece + 1]], H, move, c0, dy, du * .999)
        o += [{**s, "p": z} for z in link(q, .05)]
    return o
def bumps(seed, H, n, size, long):
    "A hand that rests, and now and then moves: sum of a few smooth shoves, each `long` mm of scan."
    r = np.random.default_rng(seed); at = np.sort(r.uniform(.03, .97, n)) * H; f = r.normal(0, size, n); l = long * r.uniform(.4, 1.6, n); return lambda y: sum(k * ease((y - a) / w) for a, k, w in zip(at, f, l))
def check():
    q = [np.c_[np.linspace(20, 180, 400), 100 + 60 * np.sin(np.linspace(0, 9, 400))]]; k = cKDTree(res(q[0], .05))
    a = copier(q, 200, lambda y: (0, 0, 0)); print("still original: copies", len(a), "largest error mm", round(max(k.query(p)[0].max() for p in a), 4))
    b = copier([A([[10., 60.], [190., 60.]])], 200, lambda y: (0, .4 * y, 0)); print("dragged along at .4: line at 60 should land at", 60 / .6, "->", np.round(np.vstack(b)[:, 1].mean(), 3))
    c = copier([A([[10., 100.], [190., 100.]])], 200, lambda y: (0, 30 * np.sin(y / 8), 0)); y = np.linspace(0, 200, 200001); g = 100 + 30 * np.sin(y / 8) - y; print("shaken: copies of one line", len(c), "rows that solve the equation", int((np.diff(np.sign(g)) != 0).sum()))
# ---- 2. the corrector
class Page:
    "What is on the paper, as the corrector sees it: a 0.5 mm picture of which stroke lies where."
    def __init__(s, W, H, k=2.): s.k = k; s.a = np.full((int(H * k) + 2, int(W * k) + 2), -1, np.int32); s.n = np.zeros(s.a.shape, np.int16); s.W, s.H = W, H
    def ix(s, p): i = (A(p) * s.k).astype(int); return np.clip(i[..., 1], 0, s.a.shape[0] - 1), np.clip(i[..., 0], 0, s.a.shape[1] - 1)
    def lay(s, p, i):
        y, x = s.ix(res(p, .4)); c = np.unique(y * s.a.shape[1] + x); s.n.ravel()[c] += 1; s.a.ravel()[c] = i
    def touch(s, q, i, r=1.):
        "Is there another stroke than i within r mm of q?"
        k = int(np.ceil(r * s.k)); y, x = s.ix(q); b = s.a[max(0, y - k):y + k + 1, max(0, x - k):x + k + 1]; return bool(((b >= 0) & (b != i)).any())
def loose(strokes, page, m=3., least=.8):
    "Ends that stop in the open: [(stroke, which end)]."
    o = []
    for i, s in enumerate(strokes):
        if arc(s["p"])[-1] < least: continue
        for e in (0, -1):
            q = s["p"][e]
            if m < q[0] < page.W - m and m < q[1] < page.H - m and not page.touch(q, i): o.append((i, e))
    return o
def go_on(p, page, i, back=14., most=1500., curl=.05, step=.5, loosen=1.):
    "Carry a line on past its end, doing what it was doing (its last direction and turning), until it meets another line, itself, or the edge."
    p = res(p, step); n = min(len(p) - 1, int(back / step)); v = np.diff(p[-n - 1:], axis=0); a = np.unwrap(np.arctan2(v[:, 1], v[:, 0])); k = np.clip(np.polyfit(np.arange(len(a)) * step, a, 1)[0] if len(a) > 4 else 0., -curl, curl) * loosen; th = a[-4:].mean(); q = [p[-1]]; L = 0.; own = {}
    while L < most:
        th += k * step; q.append(q[-1] + step * A([np.cos(th), np.sin(th)])); L += step; x = q[-1]
        if not (3 < x[0] < page.W - 3 and 3 < x[1] < page.H - 3): break
        if L > 2 and page.touch(x, i, .5): break
        c = (int(x[0]), int(x[1]))
        if c in own and L - own[c] > 8: break
        own.setdefault(c, L)
    return A(q)
def correct(strokes, W, H, pens, fog=.0, fogs=40, seed=0, curl=.05, crowd=5):
    """Rounds of correction, each with its own pen (colour, mm). Rule 1: no line may stop in the open; it is carried on until it meets something.
    Rule 2 (fog > 0): where more than `crowd` strokes share a spot of `fog` mm, it is scribbled over. A scribble has two ends, so rule 2 makes work for rule 1.
    Returns strokes and the ledger [(loose ends found, scribbles made)]."""
    S = [dict(s) for s in strokes]; P = Page(W, H); led = []; r = np.random.default_rng(seed); done = np.zeros((int(H / max(fog, 1)) + 2, int(W / max(fog, 1)) + 2), bool)
    for i, s in enumerate(S): P.lay(s["p"], i)
    for c, w in pens:
        L = loose(S, P); r.shuffle(L); n = 0
        for i, e in L:
            p = S[i]["p"]; q = go_on(p if e == -1 else p[::-1], P, i, curl=curl); S.append(dict(p=q, w=w, c=c)); P.lay(q, len(S) - 1)
        if fog:
            cells = {}
            for i, s in enumerate(S):
                for g in {tuple(v) for v in (res(s["p"], 1.) / fog).astype(int)}: cells.setdefault(g, set()).add(i)
            hot = sorted([(len(v), g) for g, v in cells.items() if len(v) > crowd and g[1] < done.shape[0] and g[0] < done.shape[1] and not done[g[1], g[0]]], reverse=True)[:fogs]
            for m, g in hot:
                done[g[1], g[0]] = True; c0 = (A(g) + .5) * fog; a = r.uniform(0, np.pi); k = int(fog * 1.3 / (w * 1.5)); u = np.repeat(np.linspace(-.65, .65, k), 2) * fog; v = np.tile([-1, 1, 1, -1], k)[:2 * k] * fog * r.uniform(.45, .85, 2 * k); z = np.c_[u, v] @ A([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) + c0; q = res(z, .5); S.append(dict(p=q, w=w, c=c)); P.lay(q, len(S) - 1); n += 1
        led.append((len(L), n)); print("round", c, w, "loose ends", len(L), "scribbles", n, flush=True)
    return S, led
# ---- 3. dots visited in the order of their size
def disc(c, r, w, a0=0.):
    "A filled dot as one spiral from its rim inwards; starts at angle a0."
    if r < w * .6: return A([[c[0] - .2, c[1]], [c[0] + .2, c[1]]])
    n = max(1., (r - w / 2) / (w * .9)); t = np.linspace(0, 2 * np.pi * (n + 1), max(16, int(14 * (n + 1)))); q = np.clip((r - w / 2) - w * .9 * np.clip(t / (2 * np.pi) - 1, 0, None), 0, None); return np.c_[c[0] + q * np.cos(t + a0), c[1] + q * np.sin(t + a0)]
def streets(R, pitch, order, lane=1., seed=0, dear=.35, origin=(0., 0.), unbroken=False):
    """Dots sit on a square raster (radius R[row, col] mm, 0 = no dot). Between them run streets. A pen visits the dots in `order`, always by street.
    A street has as many lanes as its narrowest neighbours leave room for; every new journey takes the next free lane, a full street costs more and more.
    Returns the journeys (lines), and per street the number of lanes used and available."""
    import heapq
    r = np.random.default_rng(seed); ny, nx = R.shape; ox, oy = origin; P = pitch                    # crossings at (i, j), i = 0..nx, j = 0..ny ; dot (row j, col i) lies between crossings
    Rp = np.pad(R, 1); use = [np.zeros((ny + 1, nx), int), np.zeros((ny, nx + 1), int)]; roomh = np.zeros((ny + 1, nx)); roomv = np.zeros((ny, nx + 1)); midh = np.zeros((ny + 1, nx)); midv = np.zeros((ny, nx + 1))
    for j in range(ny + 1):
        for i in range(nx): a, b = Rp[j, i + 1], Rp[j + 1, i + 1]; roomh[j, i] = P - a - b; midh[j, i] = (a - b) / 2
    for j in range(ny):
        for i in range(nx + 1): a, b = Rp[j + 1, i], Rp[j + 1, i + 1]; roomv[j, i] = P - a - b; midv[j, i] = (a - b) / 2
    cap = [np.maximum(0, roomh / lane - .5), np.maximum(0, roomv / lane - .5)]; mid = [midh, midv]
    def cost(k, e): c = cap[k][e]; u = use[k][e]; return 1. + dear * u / max(c, .3) + (6. * (u + 1 - c) / max(c, .5) if u + 1 > c else 0.)
    def go(a, goal):
        D = {a: 0.}; F = {}; q = [(0., a)]
        while q:
            d, c = heapq.heappop(q)
            if c == goal: break
            if d > D[c] + 1e-9: continue
            i, j = c
            for n, k, e in (((i + 1, j), 0, (j, i)), ((i - 1, j), 0, (j, i - 1)), ((i, j + 1), 1, (j, i)), ((i, j - 1), 1, (j - 1, i))):
                if not (0 <= n[0] <= nx and 0 <= n[1] <= ny): continue
                z = d + cost(k, e) + (.4 if c in F and (F[c][1] != k) else 0)
                if z < D.get(n, 1e18): D[n] = z; F[n] = (c, k, e); heapq.heappush(q, (z + .0, n))
        o = []; c = goal
        while c != a: o.append((c, *F[c][1:])); c = F[c][0]
        return o[::-1]
    out_ = []; prev = None; last = None
    for jj, ii in order:
        if prev is None: prev = (jj, ii); continue
        pj, pi = prev; a = min([(pi + u, pj + v) for u in (0, 1) for v in (0, 1)], key=lambda c: abs(c[0] - ii - .5) + abs(c[1] - jj - .5) + r.random() * .1); a = last if unbroken and last else a; g = min([(ii + u, jj + v) for u in (0, 1) for v in (0, 1)], key=lambda c: abs(c[0] - a[0]) + abs(c[1] - a[1]) + r.random() * .1)
        w = go(a, g); pts = [] if unbroken else [A([(pi + .5) * P, (pj + .5) * P])]; last = g; seg = []; at = a
        for n, k, e in w:
            u = use[k][e]; c = max(1, int(cap[k][e] + .5)); use[k][e] += 1; z = (((u % c) + 1) // 2) * (1 if u % 2 else -1) * lane * (1 if c % 2 else 1) + (0 if c % 2 else -lane / 2); z = np.clip(z, -roomh.max(), roomh.max()) + mid[k][e]; seg.append((k, at, n, z)); at = n
        # each run lies on its lane; where the direction changes the two lanes meet
        for q, (k, u, v, z) in enumerate(seg):
            x0, y0, x1, y1 = u[0] * P, u[1] * P, v[0] * P, v[1] * P; m = .22 * P
            if k == 0: s_ = np.sign(x1 - x0); pts += [A([x0 + s_ * m, y0 + z]), A([x1 - s_ * m, y1 + z])]
            else: s_ = np.sign(y1 - y0); pts += [A([x0 + z, y0 + s_ * m]), A([x1 + z, y1 - s_ * m])]
        prev = (jj, ii)
        if not unbroken: pts.append(A([(ii + .5) * P, (jj + .5) * P]))
        if len(pts): out_.append(A(pts) + [ox, oy])
    return out_, use, cap
if __name__ == "__main__": check()
