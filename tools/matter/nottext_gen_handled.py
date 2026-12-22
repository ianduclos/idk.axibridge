"""nottext, generator 2: HANDLED.
Flat, unevenly weighted things, each put together from a small stock of parts they all share. A thing
is wound with thread where it lies; then a finger pushes it towards a place it never quite reaches and
walks round it to push again. The winding stays behind, so core and skin no longer fit.

    generate(seed, **params) -> (strokes, size)
    python tools/matter/nottext_gen_handled.py --seed 1 --count 12 --set lay=heap
"""
from nottext_gen_lib import *
PARAMS = {
 "lay": dict(default="any", choices=["any", "one", "set", "rows", "heap", "field", "series"], text="How they lie: one alone, a loose set, rows, a heap where later covers earlier, a heap without edges, or one body again and again as it softens."),
 "count": dict(default=28, min=1, max=140, int=True, text="How many there are (a single thing ignores it)."),
 "size": dict(default=15, min=4, max=45, text="Radius of an ordinary one in mm."),
 "unequal": dict(default=.4, min=0, max=1, text="How much sizes differ on one sheet."),
 "kinds": dict(default=5, min=1, max=12, int=True, text="How many parts are in the shared stock: few makes a family, many makes strangers."),
 "winding": dict(default=6, min=0, max=30, int=True, text="Bundles of thread on each: 0 leaves only the finger's marks."),
 "thread": dict(default=.55, min=.3, max=1.4, text="Distance between neighbouring threads in mm."),
 "handling": dict(default=22, min=0, max=120, int=True, text="How many times each is pushed: the dark loose skin grows with it."),
 "knead": dict(default=.12, min=0, max=.45, text="How far the things have gone soft before they are wound."),
 "again": dict(default=1, min=1, max=4, int=True, text="How often each is wound, pushed elsewhere and wound again."),
 "vary": dict(default=.5, min=0, max=1, text="How far each seed wanders from the values above (values you set yourself are kept)."),
}
def generate(seed, **params):
    r = np.random.default_rng(seed); p = settle(PARAMS, r, params); st = [part(r) for _ in range(p["kinds"])]; sh = Sheet(); size = (300, 218); k = p["lay"]
    if p["winding"]+p["handling"]//6 < 3 and not {"winding", "handling"} <= set(params):   # a seed may starve one of the two, never both
        q = "handling" if "winding" in params else "winding" if "handling" in params else ["winding", "handling"][r.integers(2)]; p[q] = PARAMS[q]["default"]
    def thing(s, P=None, soft_=None):
        P = built(r, st) if P is None else P; a = p["knead"] if soft_ is None else soft_
        if a > .03: P = norm(Polygon(knead(P, r, 14, deep=a*1.6, wide=.2, fav=2)[1][-1]))
        q = np.zeros(3); S = []; rd = float(np.clip(1.2*a*4, .1, 1)); f = r.lognormal(0, .5)
        for g in range(p["again"]):
            if p["winding"]: S += pose(wind(P, r, p["winding"], d=p["thread"]/s, turns=(5, 8+int(20*min(3, s/18))), round_=rd, **FN), q)
            if p["handling"]:
                T, ps = handled(P, r, max(1, int(p["handling"]*f))); S += pose(smooth(T, .03), q); e = ps[-1]; q = np.r_[rot(np.array([[e[0]/15, e[1]/15]]), q[2])[0]+q[:2], q[2]+e[2]]+np.r_[r.normal(0, .3, 2), r.normal(0, .4)]
        return S
    sz = lambda: float(p["size"]*math.exp(r.normal(0, .75*p["unequal"])))
    if k == "one": size = (218, 218); p["winding"] = int(p["winding"]*2.2); sh.lay(place(thing(74), 109, 109, 74))
    elif k == "set":
        put = []; S_ = sorted([min(50, sz()) for _ in range(p["count"])], reverse=True)
        alone = r.uniform(0, .25)   # things gather against each other; a few stay away
        for s in S_:
            best = None; near = put[int(r.integers(len(put)))] if put else (r.uniform(90, 210), r.uniform(70, 150), 0); off = r.random() < alone
            for _ in range(260):
                x, y = r.uniform([s*1.1+4]*2, [296-s*1.1, 214-s*1.1])
                if any(math.hypot(x-a, y-b) < (s+c)*1.02 for a, b, c in put): continue
                if off: best = (0, x, y); break
                e = math.hypot(x-near[0], y-near[1])
                if best is None or e < best[0]: best = (e, x, y)
            if best: put.append((best[1], best[2], s)); sh.lay(place(thing(s), best[1], best[2], s, r.uniform(0, 6.3)))
    elif k == "rows":
        s0 = min(15, p["size"]*.55); y = 12+s0; n = 0; air = r.uniform(1.9, 2.8); lean = r.uniform(.82, 1.08); brk = r.uniform(.04, .2)
        while y < 208-s0 and n < 420:
            x = 13+r.exponential(7); end = r.uniform(215, 289) if r.random() < .3 else 289
            while x < end-1.6*s0 and n < 420:   # each leans on the one before; now and then a gap
                s = min(s0*1.9, s0*math.exp(r.normal(0, .8*p["unequal"]))); L = thing(s); n += 1
                if not L: continue
                lo, hi = min(q[:, 0].min() for q in L), max(q[:, 0].max() for q in L); sh.lay(place(L, x-lo*s, y+r.normal(0, .12*s0), s)); x += (hi-lo)*s*lean+(r.exponential(2.2*s0) if r.random() < brk else 0)
            y += air*s0
    elif k in ("heap", "field"):
        n = p["count"] if k == "heap" else int(np.clip(1.15*300*218/p["size"]**2, 90, 260))
        for i in range(n):
            s = min(60, sz()*(1 if k == "heap" else 2.4*math.exp(-1.6*i/n))); c = r.normal([150, 109], [46, 33]) if k == "heap" else r.uniform([0, 0], size); L = place(thing(s), *c, s, r.uniform(0, 6.3)); sh.lay(L, hull_of(L, .4))
    else:
        s = float(np.clip(p["size"], 9, 26)); rows = max(1, int(196/(2.5*s))); one = r.random() < .5; P = built(r, st); sn = None; t = 0; top = 109-(rows-1)*1.25*s
        for j in range(rows):
            if not one or sn is None: P = P if sn is None else built(r, st); sn = knead(P, r, 90, deep=.2+p["knead"], wide=.2, fav=3)[1]; t = 0
            x = 12+r.exponential(10); end = r.uniform(170, 288)
            while x < end:   # each takes the room it needs and leans on the one before
                Q = P if t == 0 else norm(Polygon(sn[min(int(t), len(sn)-1)])); z = s*math.exp(r.normal(0, .3*p["unequal"])); L = thing(z, Q, 0); lo = min(q[:, 0].min() for q in L) if L else -1; hi = max(q[:, 0].max() for q in L) if L else 1
                sh.lay(place(L, x-lo*z, top+j*2.5*s, z)); x += (hi-lo)*z*r.uniform(.88, 1.06); t += 1.3 if one else 1+t*.45
    if k == "field": sh.frame(box(0, 0, *size)); return sh.strokes(.4), size
    S = sh.strokes(.4)
    return fit(S, size), size
if __name__ == "__main__": cli(PARAMS, generate, "handled")
