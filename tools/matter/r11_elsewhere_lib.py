"""ELSEWHERE, round 11. Three foreign processes: colour that belongs to a thread and not to a place (dye), a page ordered by
thrift (nest), and lines that must wait for each other (traffic)."""
from between_g import *

# ---- dye: colour is a function of length along one continuous line
def zigzag(x0, x1, y0, y1, pitch, d=.5):
    "One thread, back and forth. x0, x1: numbers or f(y)."
    f = lambda v, y: v(y) if callable(v) else v; out = []
    for j, y in enumerate(np.arange(y0, y1, pitch)): a, b = f(x0, y), f(x1, y); out += [[a, y], [b, y]] if j % 2 == 0 else [[b, y], [a, y]]
    return res(A(out, float), d)
def arc(p): return np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
def dye(path, picture): "Wind the thread along path over a picture; every mm of it takes the colour it lies on."; return arc(path), picture(path).astype(int)
def rewind(path, dyed, slip=0., stretch=1.):
    "Lay the dyed thread along another path. slip: mm, or f(s) in mm. Returns the colour at every point; -1 where the thread has run out."
    s = arc(path) * stretch; s = s + (slip(s) if callable(slip) else slip); i = np.clip(np.searchsorted(dyed[0], s), 0, len(dyed[1]) - 1); c = dyed[1][i].copy(); c[(s > dyed[0][-1]) | (s < 0)] = -1; return c
def inked(path, c, pens, least=.8, d=.5):
    "pens: list of (colour, nib) or None for undyed thread, which nobody draws."
    out = []; e = np.r_[0, np.flatnonzero(np.diff(c)) + 1, len(c)]
    for a, b in zip(e[:-1], e[1:]):
        if c[a] >= 0 and pens[c[a]] and (b - a) * d > least: out.append(dict(p=path[a:b + 1], w=pens[c[a]][1], c=pens[c[a]][0]))
    return out

# ---- nest: pieces share a sheet; each goes where most of its line is already drawn
def nest(pieces, W, H, seed=1, tries=1500, near=1.6, step=1., anchor=None):
    r = np.random.default_rng(seed); g = np.zeros((int(H / step), int(W / step)), bool); done = []
    for i, q in enumerate(pieces):
        best = (-1e9, None); D = nd.distance_transform_edt(~g) * step if g.any() else None; q0 = [res(p, 2.) for p in q]; a = np.vstack(q0); c = (a.min(0) + a.max(0)) / 2
        for _ in range(tries if i else 200):
            t = r.uniform(0, 2 * np.pi); R = A([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]); b = (a - c) @ R; lo, hi = b.min(0), b.max(0)
            if (hi - lo > [W - 24, H - 24]).any(): continue
            o = r.uniform([12, 12] - lo, [W - 12, H - 12] - hi)
            if D is None: sc = -np.hypot(*(o - [W * .4, H * .45]))
            else: z = ((b + o) / step).astype(int); v = D[np.clip(z[:, 1], 0, g.shape[0] - 1), np.clip(z[:, 0], 0, g.shape[1] - 1)]; sc = (v < near * 2).mean()
            if sc > best[0]: best = (sc, (R, o))
        R, o = best[1]; z = [(p - c) @ R + o for p in q]; done.append(z)
        k = (np.vstack([res(p, .5) for p in z]) / step).astype(int); g[np.clip(k[:, 1], 0, g.shape[0] - 1), np.clip(k[:, 0], 0, g.shape[1] - 1)] = True
    return done
def coded(p, code, phase=0.):
    "A line drawn in a dash code: mm on, off, on, off ..."
    s = arc(p); T = np.cumsum(code); u = (s + phase) % T[-1]; k = np.searchsorted(T, u, side="right"); on = k % 2 == 0; e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); return [p[a:b + 1] for a, b in zip(e[::2], e[1::2]) if b - a >= 1]

# ---- traffic: time runs down the page, place across it. Opposite lines may only cross at a station
def traffic(stations, H, starts, closed=None, gap=2.5, dt=.5):
    """starts: list of (time, direction +1/-1, speed mm place per mm time, kind). Each track between two stations is single.
    closed(x, t) -> bool: a place that is shut at that time. Returns [(points, kind)]."""
    S = A(stations, float); n = len(S); trains = [dict(t0=t, d=d, v=v, k=k, at=0 if d > 0 else n - 1, x=None, p=[], end=False) for t, d, v, k in sorted(starts)]; seg = [dict(d=0, n=0, last=-99.) for _ in range(n - 1)]
    for t in np.arange(0, H, dt):
        for a in trains:
            if a["end"] or t < a["t0"]: continue
            if a["x"] is None:
                x = S[a["at"]]; a["p"].append((x, t)); nx = a["at"] + a["d"]
                if nx < 0 or nx >= n: a["end"] = True; continue
                g = seg[min(a["at"], nx)]
                if (g["n"] == 0 or (g["d"] == a["d"] and t - g["last"] > gap)) and not (closed and closed(x + a["d"] * 3, t)): g["d"] = a["d"]; g["n"] += 1; g["last"] = t; a["x"] = x
            else:
                nx = S[a["at"] + a["d"]]; x = a["x"] + a["d"] * a["v"] * dt
                if closed and closed(x, t): a["p"].append((a["x"], t)); continue
                if (x - nx) * a["d"] >= 0: g = seg[min(a["at"], a["at"] + a["d"])]; g["n"] -= 1; a["at"] += a["d"]; a["x"] = None; x = nx
                else: a["x"] = x
                a["p"].append((x, t))
    return [(A(a["p"]), a["k"]) for a in trains if len(a["p"]) > 3]
T0 = "r11-elsewhere"; WORK = OUT / T0 / "work"; WORK.mkdir(parents=True, exist_ok=True)
def crop(name, x, y, w, h, out):
    d = json.loads((OUT / T0 / "all" / f"{name}.json").read_text()); W = max(d["size"]); im = Image.open(OUT / T0 / "all" / f"{name}.jpg"); k = im.width / d["size"][0]; im.crop([int(v * k) for v in (x, y, x + w, y + h)]).save(WORK / out)
def run(space): main(space, T0)

def traffic2(stations, H, starts, closed=None, gap=2.2, fair=6, plat=.8, dt=.5, rest=0., soft=1.2, single=True, manners=None, ground=None):
    """As traffic, but nobody overtakes on a track, everyone who waits has a platform of their own, and after `fair` journeys
    a direction must give way if somebody is waiting on the other side. rest(station, t) -> mm of time everyone stands there.
    starts: (time, direction, speed, kind) or (time, direction, speed, kind, from station, to station)."""
    S = A(stations, float); n = len(S); T = []
    for q in sorted(starts, key=lambda q: q[:4]):
        t, d, v, k = q[:4]; a0, b0 = q[4:6] if len(q) > 4 else ((0, n - 1) if d > 0 else (n - 1, 0)); T.append(dict(t0=t, d=d, v=v, k=k, at=a0, to=b0, x=None, slot=None, p=[], end=False, since=0.))
    seg = [[dict(d=0, q=[], run=0) for _ in range(n - 1)] for _ in (0, 1)]; one = lambda i, d: seg[0 if single or d > 0 else 1][i]; slots = [set() for _ in range(n)]
    base = gap; gp = lambda a: manners[a['k']] if manners else base
    def stand(a):
        s = slots[a["at"]]; k = 0
        while k in s: k += 1
        s.add(k); a["slot"] = k
    def place(a): k = a["slot"]; return S[a["at"]] + (k + 1) // 2 * plat * (1 if k % 2 else -1)
    for t in np.arange(0, H, dt):
        live = [a for a in T if not a["end"] and t >= a["t0"]]; want = {}
        for a in live:
            if a["x"] is None:
                if a["slot"] is None: stand(a); a["since"] = t
                if a["at"] != a["to"]: want.setdefault((min(a["at"], a["at"] + a["d"]), a["d"]), 0); want[(min(a["at"], a["at"] + a["d"]), a["d"])] += 1
        for a in live:
            if a["x"] is None:
                a["p"].append((place(a), t))
                if a["at"] == a["to"]: a["end"] = True; slots[a["at"]].discard(a["slot"]); continue
                if t - a["since"] < (rest(a["at"], t) if callable(rest) else rest): continue
                i = min(a["at"], a["at"] + a["d"]); g = one(i, a["d"]); other = want.get((i, -a["d"]), 0) if single else 0
                if closed and closed(S[a["at"]] + a["d"] * gap, t): continue
                if g["q"] and (g["d"] != a["d"] or abs(g["q"][-1]["x"] - S[a["at"]]) < gp(a)): continue
                if g["d"] == a["d"] and g["run"] >= fair and other: continue
                if g["d"] != a["d"]: g["d"], g["run"] = a["d"], 0
                g["run"] += 1; g["q"].append(a); a["x"] = S[a["at"]]; slots[a["at"]].discard(a["slot"]); a["slot"] = None
            else:
                g = one(min(a["at"], a["at"] + a["d"]), a["d"]); nx = S[a["at"] + a["d"]]; x = a["x"] + a["d"] * a["v"] * dt * (ground(a["x"], t) if ground else 1); i = g["q"].index(a)
                if i: b = g["q"][i - 1]["x"] - a["d"] * gp(a); x = min(x, b) if a["d"] > 0 else max(x, b); x = max(x, a["x"]) if a["d"] > 0 else min(x, a["x"])
                if closed and closed(x + a["d"], t): x = a["x"]
                if (x - nx) * a["d"] >= 0: g["q"].remove(a); a["at"] += a["d"]; a["x"] = None; stand(a); a["since"] = t; x = place(a)
                else: a["x"] = x
                a["p"].append((x, t))
    out = []
    for a in T:
        if len(a["p"]) < 6: continue
        p = A(a["p"], float); p[:, 0] = nd.gaussian_filter1d(p[:, 0], soft / dt, mode="nearest") if soft else p[:, 0]; out.append((p, a["k"], a))
    return out
def body_shut(Z, W, H, w=14, blur=4, cut=.45):
    "A hidden drawing as closed track."
    g = haze(Z, W, H, w, blur); a = g.a > cut; ny, nx = a.shape; return lambda x, t: bool(a[min(ny - 1, max(0, int(t * g.k[1]))), min(nx - 1, max(0, int(x * g.k[0])))])
def steps(W, n, r, m=16): s = r.uniform(.5, 1.7, n - 1); return m + (W - 2 * m) * np.r_[0, np.cumsum(s)] / s.sum()

def ribbon_map(c, wide, W0):
    "Time along the line c, place (0..W0) across it. wide: mm or f(u)."
    c = res(c, 1.); c = np.c_[nd.gaussian_filter1d(c[:, 0], 12), nd.gaussian_filter1d(c[:, 1], 12)]; c = res(c, 1.); t = np.gradient(c, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; t = np.c_[nd.gaussian_filter1d(t[:, 0], 14), nd.gaussian_filter1d(t[:, 1], 14)]; t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; n = np.c_[-t[:, 1], t[:, 0]]; i = np.arange(len(c))
    def f(p): u = np.clip(p[:, 1], 0, len(c) - 1); w = wide(u / len(c)) if callable(wide) else wide; at = lambda v: np.c_[np.interp(u, i, v[:, 0]), np.interp(u, i, v[:, 1])]; return at(c) + at(n) * ((p[:, 0] / W0 - .5) * w)[:, None]
    return f, len(c)
def inkfit(o, W, H, m=14): a = np.vstack([s["p"] for s in o]); lo, hi = a.min(0), a.max(0); k = min((W - 2 * m) / (hi - lo)[0], (H - 2 * m) / (hi - lo)[1]); return [{**s, "p": (s["p"] - (lo + hi) / 2) * k + [W / 2, H / 2]} for s in o], round(float(k), 3)

# ---- wet: a line may only be crossed when it is dry
def wet(W, H, folk, T, dry=900, gap=1.7, step=.7, cell=.5, shut=None, seed=1, wobble=0., out=60., temper=None):
    """Travellers on a sheet, all at once. folk: dicts with t0 (step they set out), p (start), way (k x 2 points to visit in turn), kind, and
    optionally patient (True: stands before a wet line and then goes straight over; False: walks along it), reach (mm at which a point counts as visited),
    turn (rad per step), dry (their own ink). dry: steps until a line may be crossed, a number or f(xy) -> steps. shut(xy, t) -> bool: ground nobody may enter.
    Returns [(points, kind, waited)] with waited = 0..1 per point, how far off their wanted course they were."""
    r = np.random.default_rng(seed); n = len(folk); m = out; gw, gh = int((W + 2 * m) / cell), int((H + 2 * m) / cell); till = np.full((gh, gw), -1.); who = np.full((gh, gw), -1); when = np.full((gh, gw), -1e9)
    P = A([f["p"] for f in folk], float); way = [A(f["way"], float).reshape(-1, 2) for f in folk]; at = np.zeros(n, int); t0 = A([f["t0"] for f in folk]); pat = A([f.get("patient", False) for f in folk]); reach = A([f.get("reach", 8.) for f in folk]); mt = A([f.get("turn", .35) for f in folk])
    G = A([w[0] for w in way]); h = np.arctan2(*(G - P).T[::-1]); done = np.zeros(n, bool); still = np.zeros(n, int); mad = np.full(n, -1); path = [[] for _ in range(n)]; off = [[] for _ in range(n)]; mem = 3.2 * gap / step
    fan = np.r_[0, np.repeat(np.linspace(.12, 1, 13), 2) * np.tile([1, -1], 13)]; look = np.arange(1, 5) * gap * .55; k = int(gap / cell) + 1; yy, xx = np.mgrid[-k:k + 1, -k:k + 1]; near = xx ** 2 + yy ** 2 <= (gap / cell) ** 2; dx, dy = xx[near], yy[near]
    def blocked(q, i, t):
        x = np.clip(((q[..., 0] + m) / cell).astype(int), 0, gw - 1); y = np.clip(((q[..., 1] + m) / cell).astype(int), 0, gh - 1); own = (who[y, x] == i) & ((t - when[y, x] < mem) | (mad[i] > t)); b = (till[y, x] > t) & ~own
        return b | shut(q.reshape(-1, 2), t).reshape(b.shape) if shut else b
    for t in range(T):
        live = np.flatnonzero((t >= t0) & ~done)
        if not len(live): continue
        for i in live:
            while np.hypot(*(way[i][at[i]] - P[i])) < reach[i]:
                at[i] += 1
                if at[i] == len(way[i]): done[i] = True; at[i] -= 1; break
        live = live[~done[live]]
        if not len(live): continue
        g = A([way[i][at[i]] for i in live]); want = np.arctan2(*(g - P[live]).T[::-1]) + (wobble * r.normal(size=len(live)) if wobble else 0)
        cur = h[live]; turnto = (want - cur + np.pi) % (2 * np.pi) - np.pi; base = np.clip(turnto, -mt[live], mt[live]); lim = np.where(pat[live], .0, 1.)
        a = cur[:, None] + np.c_[base[:, None] , np.repeat(mt[live][:, None] * 2.2, len(fan), 1) * fan * lim[:, None]]; q = P[live][:, None, None] + look[None, None, :, None] * np.stack([np.cos(a), np.sin(a)], -1)[:, :, None]
        b = blocked(q, live[:, None, None], t); free = np.where(b.any(2), b.argmax(2), len(look)); err = np.abs((a - want[:, None] + np.pi) % (2 * np.pi) - np.pi); cost = err - 3. * np.minimum(free, 4) + .25 * np.abs(a - cur[:, None]); j = cost.argmin(1); ok = free[np.arange(len(live)), j] >= 1; ok &= ~(pat[live] & (free[:, 0] < 2))
        for z, i in enumerate(live):
            if not ok[z]:
                if pat[i]: continue
                still[i] += 1; h[i] += r.choice([-1, 1]) * .5
                if temper and still[i] > temper: mad[i] = t + 90; still[i] = 0
                continue
            h[i] = a[z, j[z]]; P[i] = P[i] + step * A([np.cos(h[i]), np.sin(h[i])]); path[i].append(P[i].copy()); off[i].append(err[z, j[z]] / np.pi)
            x, y = int((P[i][0] + m) / cell) + dx, int((P[i][1] + m) / cell) + dy; v = (x >= 0) & (x < gw) & (y >= 0) & (y < gh); x, y = x[v], y[v]; till[y, x] = t + (folk[i]["dry"] if "dry" in folk[i] else dry(P[i][None])[0] if callable(dry) else dry); who[y, x] = i; when[y, x] = t
    return [(A(p), f["kind"], A(o)) for p, o, f in zip(path, off, folk) if len(p) > 5]
def edge_point(r, W, H, s, m=30): u = r.uniform(.05, .95); return A([[u * W, -m], [W + m, u * H], [u * W, H + m], [-m, u * H]][s % 4])
def smooth(p, s=1.6): return np.c_[nd.gaussian_filter1d(p[:, 0], s, mode="nearest"), nd.gaussian_filter1d(p[:, 1], s, mode="nearest")]
