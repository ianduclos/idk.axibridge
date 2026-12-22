"""The cycle: copyists dig a rut, the rut wears the ground through, torn ends grow into the hole, the copyists copy what grew.
A stroke has a kind k: 'g' ground, 'n' new growth, 'r' rut."""
from r11_again_lib import *
from r11_again_lean import Seen
class Read(Seen):
    "Seen, but the eye takes in at most `cap` points at a time."
    cap = 220
    def near(s, h, r):
        x, y = (h // s.z).astype(int); z = [l for a in (-1, 0, 1) for b in (-1, 0, 1) for l in (s.b.get((x + a, y + b)),) if l]; n = sum(map(len, z)); k = max(1, n // s.cap); c = A([i for l in z for i in l[len(l) % k::k]], int)
        return c[((s.P[c] - h) ** 2).sum(1) < r * r] if len(c) else c
def copyist(S, W, H, metres, seed, c, w=.4, t=0, see=8., chunk=(10, 26), tremble=.3, hold=.5, slip=1.2, at=None, off=25, d=1, G=None, steady=1., stay=0):
    """One copyist. Reads everything on the page while writing on it. at: where to begin (a point). slip: how loosely he comes back to the line.
    off: he may follow a line this far off the paper before he turns round."""
    r = np.random.default_rng(seed); G = G or Read(W, H, [s["p"] for s in S], 8); h = A(at, float) if at is not None else G.P[r.integers(G.n)].copy(); out = []; cur = [h[None]]; tot = 0; td = None; stuck = 0; since = 0
    while tot < metres * 1000:
        near = G.near(h, see)
        if not len(near): near = G.near(h, see * 2)
        if not len(near): break
        v = np.hypot(*(G.P[near] - h).T) / see; dot = G.T[near] @ td if td is not None else np.full(len(near), float(d)); i = int(near[np.argmin(v * steady + (1 - np.abs(dot)) * 4 - r.gumbel(size=len(near)) * .12 * slip)]); e = 1 if (G.T[i] @ td if td is not None else d) > 0 else -1
        j = i + e * np.arange(int(r.uniform(*chunk)) + 1); j = j[(j >= 0) & (j < G.n)]; j = j[G.L[j] == G.L[i]]
        out_ = not (-off < h[0] < W + off and -off < h[1] < H + off) and td is not None and ((h - [W / 2, H / 2]) @ td > 0)
        if len(j) < 4 or out_:   # the line stops here: he turns round
            stuck += 1; td = -td if td is not None else None; d = -d
            if stuck > 12:
                i = r.integers(G.n)
                if stay: z = r.integers(0, G.n, 3000); z = z[(np.hypot(*(G.P[z] - h).T) < stay) & (np.abs(G.T[z] @ td) > .92 if td is not None else True)]; i = z[0] if len(z) else i
                h = G.P[i].copy(); out.append(np.vstack(cur)); cur = [h[None]]; td = None; stuck = 0
            continue
        stuck = 0; x = G.P[j] - G.P[j[0]]; u = np.linspace(0, 1, len(x))[:, None]; x = x + (G.P[j[0]] - h) * hold * ease(u) + r.normal(0, tremble * np.sqrt(len(x)) * .5, 2) * ease(u); q = h + x
        # come in along the way the hand was going, not at an angle
        if td is not None: f = np.exp(-np.arange(len(q)) / 3.)[:, None]; s0 = q[min(3, len(q) - 1)] - q[0]; q = q + (td * np.hypot(*s0) - s0) * f * (np.arange(len(q)) / 3.)[:, None]
        cur.append(q[1:]); G.add(q); td = q[-1] - q[-min(6, len(q))]; td = td / max(1e-6, np.hypot(*td)); h = q[-1]; tot += len(q)
    out.append(np.vstack(cur)); smooth = lambda p: np.c_[nd.gaussian_filter1d(p[:, 0], 1.6), nd.gaussian_filter1d(p[:, 1], 1.6)]
    return [dict(p=smooth(p), c=c, w=w, t=t, k="r") for p in out if len(p) > 8], G
def worn(S, W, H, seed, much=.55, reach=9., fray=22., kinds="gn", since=0, uneven=.5, step=2.):
    "Where the rut is heavy, what lies under and beside it wears through; every torn thread frays back along itself. The rut stays. much < 0: a quantile of the rut itself."
    rut = [s for s in S if s["k"] == "r" and s["t"] >= since]; R = ink(rut, W + 80, H + 80, step, 0) if False else None
    pad = 40; q = [{**s, "p": s["p"] + pad} for s in rut]; R = ink(q, W + 2 * pad, H + 2 * pad, step, reach); g = weather(seed, W + 2 * pad, H + 2 * pad, 22); G = Grid(R, W + 2 * pad, H + 2 * pad); much = np.quantile(G.at(np.vstack([z['p'] for z in q])), -much) if much < 0 else much; f = lambda x: G.at(x + pad) * (1 + uneven * g.at(x + pad)) > much
    r = np.random.default_rng(seed); out = []
    for s in S:
        if s["k"] not in kinds: out.append(s); continue
        m = f(s["p"])
        if not m.any(): out.append(s); continue
        e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); m = m.copy()
        for a, b in zip(e[::2], e[1::2]): m[max(0, a - int(r.exponential(fray))):b + int(r.exponential(fray))] = True
        k = np.flatnonzero(np.diff(np.r_[0, (~m).astype(int), 0])); out += [{**s, "p": s["p"][a:b]} for a, b in zip(k[::2], k[1::2]) if b - a > 5]
    return out
def regrow(S, W, H, seed, c, w, t, gap=2.4, turn_=.02, wob=.0, reach=700, kinds="g", some=1., off=20, need=6, blind=1):
    "Loose ends inside the paper carry on, each with its own steady turn, until they touch something."
    r = np.random.default_rng(seed); G = Read(W, H, [s["p"] for s in S], 6); G.cap = 400; tips = []
    for i, s in enumerate(S):
        p = s["p"]
        if s["k"] not in kinds or len(p) < 8: continue
        for h, v in ((p[0], p[0] - p[5]), (p[-1], p[-1] - p[-6])):
            if 4 < h[0] < W - 4 and 4 < h[1] < H - 4 and r.random() < some: tips.append(dict(h=h.copy(), t=v / max(1e-6, np.hypot(*v)), id=i, a=r.normal(0, turn_), x=[h.copy()], n=0, on=True, z=int(r.integers(0, 12)), dead=False))
    n0 = G.m; G.m += len(tips)
    for a, T in enumerate(tips): T["line"] = n0 + a
    for step in range(reach):
        go = [T for T in tips if T["on"]]
        if not go: break
        for T in go:
            if T["z"]: T["z"] -= 1; continue
            c_ = G.near(T["h"] + T["t"] * gap * .8, gap)
            if len(c_) and T["n"] > blind:
                own = (G.L[c_] == T["line"]) if T["n"] < 24 else np.zeros(len(c_), bool)
                if T["n"] >= 24: own = (G.L[c_] == T["line"]) & (np.hypot(*(G.P[c_] - T["h"]).T) < 0)
                recent = (G.L[c_] == T["line"]) & (((G.P[c_] - T["h"]) @ T["t"]) <= .3)
                c_ = c_[~(own | recent | ((G.L[c_] == T["id"]) & (T["n"] < 14)))]
                if len(c_): T["on"] = False; T["x"].append(G.P[c_[np.argmin(np.hypot(*(G.P[c_] - T["h"]).T))]].copy()) if T["n"] > need else None; continue
            a = T["a"] + wob * np.sin(T["n"] / 17. + T["line"]); a *= min(1, T["n"] / 20); t_ = T["t"]; t_ = A([t_[0] * np.cos(a) - t_[1] * np.sin(a), t_[0] * np.sin(a) + t_[1] * np.cos(a)]); T["t"] = t_; T["h"] = T["h"] + t_; T["n"] += 1; T["x"].append(T["h"].copy())
            if T["n"] % 3 == 0: G.add(A(T["x"][-4:]), T["line"])
            if not (-off < T["h"][0] < W + off and -off < T["h"][1] < H + off): T["on"] = False
    return S + [dict(p=A(T["x"]), c=c, w=w, t=t, k="n") for T in tips if len(T["x"]) > need]
def K(ps, c, w, k="g", t=0): return [dict(p=p, c=c, w=w, t=t, k=k) for p in ps if len(p) > 2]
def page(S, W, H, m=0): return trim(S, W, H, m) if m else S

def tighten(S, W, H, much, wide, kinds="g", since=0, near=2., most=30.):
    "The rut is a thread drawn tight: what lies beside it is pulled in, less and less with distance."
    pad = 60; R = ink([{**s, "p": s["p"] + pad} for s in S if s["k"] == "r" and s["t"] >= since], W + 2 * pad, H + 2 * pad, 2., wide); g = Grid(R, W + 2 * pad, H + 2 * pad)
    def f(q): v = g.slope(q + pad) * much * wide; l = np.hypot(*v.T); return v * (np.minimum(l, most) / np.maximum(l, 1e-9))[:, None]
    a = [s for s in S if s["k"] in kinds]; return move(a, f) + [s for s in S if s["k"] not in kinds]
def long(S, kinds, least): return [s for s in S if s["k"] in kinds and len(s["p"]) > least]
