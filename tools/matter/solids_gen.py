"""solids generator 1, "push": flat outlines are pushed through space from different sides, and the thing is what they
agree on, or what happens when none gives way, or what is left standing when the wall they bored is taken away.

    .local/gesture/.venv/bin/python tools/matter/solids_gen.py --seed 1 --count 12 --set make=plates --set rough=0.8
Offline, deterministic. A parameter left at "seed" is chosen by the seed. Nothing is picked or repaired by hand.
(engine: solids_push.py by Fable; plates, cores, wall and the coarse line: solids_o_push.py by Opus)
"""
import os; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
from solids_o_push import *
from scipy.spatial import ConvexHull
from scipy.ndimage import binary_dilation

PARAMS = {
    "make": dict(default="seed", choices=["agree", "plates", "thicket", "cores", "wall"], help="What the pushes leave: the body they agree on, thick plates standing through each other, a whole sheet of such plates, the cores drilled out of a wall that is gone, or the wall itself."),
    "outlines": dict(default="seed", choices=["soft", "cut", "mixed", "implements"], help="Which outlines are pushed: bumpy closed lines, straight-sided blanks, both, or both with drilled implements among them."),
    "pushes": dict(default="seed", min=2, max=14, help="How many outlines are pushed; a single thing uses two or three, cores and walls use many."),
    "slant": dict(default="seed", min=0., max=1., help="How far the pushes lean away from square to each other."),
    "thick": dict(default="seed", min=.05, max=.6, help="Thickness of the plates, or of the wall: paper to slab."),
    "hollow": dict(default="seed", min=0., max=1., help="How much of the place where the pushes agree is taken out again."),
    "rough": dict(default="seed", min=0., max=1., help="How coarsely the thing is measured before it is drawn; at 1 the ridges stutter like a cut in lino and are not repaired."),
    "count": dict(default="seed", min=1, max=5, help="How many things are put down on the table (agree and plates only)."),
    "ply": dict(default="seed", min=0, max=5, help="How many layers the plates are glued from; they show as thin lines on the cut edges only. 0 is solid."),
    "near": dict(default="seed", min=.5, max=2.2, help="How near: under 1 the thing sits in the sheet, over 1.3 the sheet is inside it."),
}
def settle(given, draw):
    for k in given:
        if k not in PARAMS: raise KeyError(f"unknown parameter {k}; choose from {', '.join(PARAMS)}")
    out = {}
    for k, d in PARAMS.items():
        v = given.get(k, d["default"]); v = draw[k] if v == "seed" else v
        if "choices" in d:
            if v not in d["choices"]: raise ValueError(f"{k} must be one of {d['choices']}")
        else: v = type(d["max"])(min(max(float(v), d["min"]), d["max"]))
        out[k] = v
    return {**draw, **out}      # what is not in PARAMS (uneven) is the seed's own business
def pick(r, opts, p): return opts[int(r.choice(len(opts), p=p))]
def draws(r, make=None):
    mk_ = pick(r, ["agree", "plates", "thicket", "cores", "wall"], [.08, .37, .23, .2, .12]); mk_ = make if make not in (None, "seed") else mk_; many = mk_ in ("cores", "wall")
    return dict(make=mk_, outlines=pick(r, ["soft", "cut", "mixed", "implements"], [.3, .15, .35, .2]), pushes=int(r.integers(7, 12)) if many else int(r.integers(8, 15)) if mk_ == "thicket" else int(r.choice([2, 3], p=[.45, .55])),
                slant=float(r.random() ** 1.5), thick=float(np.exp(r.uniform(np.log(.08), np.log(.5)))), uneven=float(r.random() ** 2), hollow=float(r.choice([0, r.uniform(.2, .8)], p=[.3, .7])),
                rough=float(pick(r, [0., .35, 1.], [.5, .2, .3]) * r.uniform(.7, 1)), count=int(r.choice([1, 2, 3, 4], p=[.6, .1, .2, .1])), near=float(r.uniform(.85, 1.12)), ply=int(r.choice([0, 0, 2, 3, 4], p=[.15, .15, .2, .3, .2])))
KIND = dict(soft=("soft", "soft"), cut=("cut", "cut"), mixed=("soft|cut", "soft|cut"), implements=("soft|cut", "tool|arch|cut"))

def thing(r, p, n):
    """one node from two or three pushes"""
    k = min(3, p["pushes"]); a, b = KIND[p["outlines"]]; sl = p["slant"] * .7; ex = [ext(outline(r, a if i != 1 else b), AX[i] @ rotm(r.choice([0, np.pi / 2, np.pi])) @ anyR(r, sl * (i > 0))) for i in range(k)]
    if p["make"] == "agree":
        w = inter(ex)
        if p["hollow"] > 0 and k == 3: w = (ex[0] & ex[1]) - grow(ex[2], -.02).scale(1 - .6 * p["hollow"])   # the third push goes right through instead of agreeing
        return w
    t = p["thick"] * np.exp(r.normal(size=k) * 1.1 * p["uneven"]); t = np.clip(t, .03, .7); w = None
    for i in range(k): q = ex[i] & slab(float(t[i])).at([0, 0, 0], AX[i]); w = q if w is None else w | q
    if p["hollow"] > 0: w = w - (ex[0] & ex[1]).scale(.35 + .6 * p["hollow"])
    w.plates = [(3 * i, np.zeros(3), np.asarray(AX[i])[:, 2], float(t[i])) for i in range(k)]; return w
def thicket(r, p):
    """many plates, none giving way, as large as the sheet; two of three directions come back, so that it was built and did not fall"""
    a, b = KIND[p["outlines"]]; w = None; pl = []; F = [rotm(r.normal() * .1, r.normal() * .15) @ A @ rotm(0, 0) for A in AX]
    for i in range(p["pushes"]):
        M = np.asarray(F[int(r.choice(3, p=[.25, .4, .35]))]) @ anyR(r, .1 + .6 * p["slant"]); c = np.array([U(r, -1.9, 1.9), U(r, -1.3, 1.3), U(r, -.7, .7)]); t = float(np.clip(p["thick"] * .7 * np.exp(r.normal() * 1.1 * p["uneven"]), .035, .4)); k = U(r, .75, 1.5)
        q = (ext(outline(r, a if r.random() < .5 else b), rotm(U(r, 0, 6.28))).scale(k) & slab(t)).at(c, M); w = q if w is None else w | q; pl.append((3 * i, c, M[:, 2], t))
    w.plates = pl; return w
def layers(sol, node, n):
    """the glue lines of a plate: they run along its cut edge and nowhere else"""
    out = []
    if n < 2: return out
    for lab, c, d, t in getattr(node, "plates", []):
        m = (sol.lab[sol.t] == lab).all(1)
        if m.any():
            g = (sol.v - c) @ d
            for v in np.linspace(-t, t, n + 1)[1:-1]: out += [resample(x, .012) for x in sol.level(g, v, tmask=m)]
    return [x for x in out if len(x) > 12]
def look2(qs, size, w, ply, eps):
    """the drawing, then the glue lines, thin"""
    o = once(look(qs, size, w, eps=eps), size)
    if not any(ply): return o
    h = Hits(joined(qs), size)
    for cs in ply:
        for c in cs:
            c = resample(c, .4)
            if len(c) < 8: continue
            f = med(behind(h, c, eps), 3); f = np.where((c[:, 0] < 1) | (c[:, 1] < 1) | (c[:, 0] > size[0] - 1) | (c[:, 1] > size[1] - 1), 3, f); o += [x for l, q in runs(c, f > 0) if not l and len(q) > 7 for x in st([q], .18)]
    return o
def chatter(q, r):
    """coarse: ridges come from the sample labels themselves and are left as they fall"""
    q.crz = [c for g in np.unique(q.lab) for c in q.level(np.where(q.lab == g, 1., -1.) * (.3 + .7 * r.random(len(q.v))), 0)]; return q
def rest(sol, r):
    """a turn that puts the thing down on one of the faces it can stand on"""
    v = sol.v[r.choice(len(sol.v), min(len(sol.v), 3000), replace=False)]; h = ConvexHull(v); com = sol.v.mean(0); n = h.equations[:, :3]; tri = v[h.simplices]; ar = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    key = np.round(n * 6).astype(int); u, inv = np.unique(key, axis=0, return_inverse=True); A = np.bincount(inv.ravel(), ar); ok = np.zeros(len(u), bool)
    for i in range(len(tri)):   # the centre of weight must stand over the face
        a, b, c = tri[i]; m = n[i]; x = com - m * ((com - a) @ m); w = np.array([np.cross(b - a, x - a) @ m, np.cross(c - b, x - b) @ m, np.cross(a - c, x - c) @ m])
        if (w >= 0).all() or (w <= 0).all(): ok[inv.ravel()[i]] = True
    A = np.where(ok, A, 0) if ok.any() else A; g = int(r.choice(len(u), p=A / A.sum())); d = n[inv.ravel() == g].mean(0); d /= np.linalg.norm(d)
    x = np.cross(d, unit(r)); x /= np.linalg.norm(x); return np.stack([x, np.cross(-d, x), -d])   # d (the foot) goes to -z
def once(strokes, size, d=.45, px=.15, minlen=1.2):
    """a line that lies on one already drawn is not drawn again"""
    W, H = int(size[0] / px) + 2, int(size[1] / px) + 2; T = np.zeros((H, W), bool); k = max(1, int(round(d / px))); out = []
    for s in sorted(strokes, key=lambda s: -len(s["p"])):
        q = resample(s["p"], px * 1.5); i = np.clip((q[:, 0] / px).round().astype(int), 0, W - 1); j = np.clip((q[:, 1] / px).round().astype(int), 0, H - 1); free = ~T[j, i]
        for l, piece in runs(q, free):
            if l and len(piece) * px * 1.5 > minlen: out.append({**s, "p": thin(piece)})
        M = np.zeros((H, W), bool); M[j, i] = True; j0, j1, i0, i1 = max(j.min() - k, 0), j.max() + k + 1, max(i.min() - k, 0), i.max() + k + 1; T[j0:j1, i0:i1] |= binary_dilation(M[j0:j1, i0:i1], iterations=k)
    return out

def centre(o, size, m=8):
    """what does not reach the edges is moved to the middle of the sheet"""
    if not o: return o
    P = np.vstack([s["p"] for s in o]); lo, hi = P.min(0), P.max(0); d = np.array(size) / 2 - (lo + hi) / 2
    for a in range(2):
        if lo[a] < m and hi[a] > size[a] - m: d[a] = 0          # it runs off both sides: leave it
        elif lo[a] < m or hi[a] > size[a] - m: d[a] = 0 if hi[a] - lo[a] > .6 * size[a] else d[a]
    return [{**s, "p": s["p"] + d} for s in o]
def generate(seed, **params):
    """-> strokes, size"""
    for go in range(5):   # an empty or broken sheet is made again
        r = np.random.default_rng((seed, go)); p = settle(params, draws(r, params.get("make"))); size = (300, 218) if r.random() < .75 else (260, 260); ro = p["rough"]; w = .4
        try:
            if p["make"] in ("cores", "wall"):
                a, b = KIND[p["outlines"]]; n = p["pushes"]; R = rotm(r.normal() * .1, U(r, .3, .6), r.normal() * .25); k = 56 * min(p["near"], 1.25) * min(size) / 218; ctr = [size[0] / 2, size[1] / 2, 0]; res = int(260 - 200 * ro)
                C = pushes(r, n, a + "|" + b, slant=.15 + .6 * p["slant"], k=(.45, .9) if n > 7 else (.65, 1.1), area=(2.4, 1.7) if n > 7 else (1.7, 1.2))
                if p["make"] == "wall": qs = [place3(plate(C, max(.15, p["thick"] * 1.6), n=res), R, k, ctr)]
                else:
                    qs = []
                    for c in C: s = Solid(c & box(3.2, 2.3, float(np.clip(p["thick"] * 2 * np.exp(r.normal() * p["uneven"]), .14, 1.15))), [3.3, 2.4, 1.25], max(50, int(res * .75))); s.crz = s.creases() if ro < .5 else []; qs.append(place3(s, R, k, ctr))
                if ro >= .5: qs = [chatter(q, r) for q in qs]
                o = once(look(qs, size, w, eps=3 if ro >= .5 else 1.2), size)
            elif p["make"] == "thicket":
                nd = thicket(r, p); s = Solid(nd, [3.5, 2.9, 2.3], int(300 - 215 * ro)); s.crz = s.creases() if ro < .5 else []; R = rotm(0, U(r, .35, .8), 0) @ rotm(U(r, -.5, .5)); k = 72 * p["near"]; at = [size[0] / 2, size[1] / 2, 0]
                ls = [x @ R.T * k + at for x in layers(s, nd, p["ply"])]; q = place3(s, R, k, at); q = chatter(q, r) if ro >= .5 else q; o = look2([q], size, w, [ls], 3 if ro >= .5 else 1.2)
            else:
                m = p["count"]; res = int((185 if m == 1 else 130) - (130 if m == 1 else 85) * ro); nds = [thing(r, p, res) for _ in range(m)]; sols = [mk(z, res) for z in nds]; ly = [layers(s, z, p["ply"]) for s, z in zip(sols, nds)]
                if m == 1: 
                    M = rest(sols[0], r) if r.random() < .5 else cam(r); qs = [fit(sols[0], M, size, .85 * p["near"])]; i0 = int(np.argmax(np.linalg.norm(sols[0].v - sols[0].v[0], axis=1))); kk = np.linalg.norm(qs[0].v[i0] - qs[0].v[0]) / np.linalg.norm(sols[0].v[i0] - sols[0].v[0]); d0 = qs[0].v[0] - sols[0].v[0] @ M.T * kk
                    ly = [[x @ M.T * kk + d0 for x in ly[0]]]
                else:   # put down on one table, looked at from above
                    V = rotm(0, U(r, .75, 1.05)) @ rotm(U(r, 0, 6.283)); P = []; rad = []; Rs = []
                    for s in sols:
                        Rr = rotm(U(r, 0, 6.283)) @ rest(s, r); v = s.v @ Rr.T; kk = U(r, .6, 1.); c = (v[:, :2].min(0) + v[:, :2].max(0)) / 2; rd = np.linalg.norm(v[:, :2] - c, axis=1).max() * kk
                        for _ in range(200):
                            x = r.normal(size=2) * (.3 + .2 * len(P))
                            if all(np.linalg.norm(x - y) > (rd + q) * .9 for y, q in zip(P, rad)): break
                        P.append(x); rad.append(rd); Rs.append((Rr, kk, np.array([x[0] - c[0] * kk, x[1] - c[1] * kk, -v[:, 2].min() * kk])))
                    A = np.vstack([(s.v @ Rr.T * kk + c) @ V.T for s, (Rr, kk, c) in zip(sols, Rs)]); lo, hi = A[:, :2].min(0), A[:, :2].max(0); k = .86 * p["near"] * min(size[0] / (hi[0] - lo[0]), size[1] / (hi[1] - lo[1])); at = np.array(size) / 2 - (lo + hi) / 2 * k
                    qs = [place3(s, V @ Rr, k * kk, V @ c * k + [at[0], at[1], 0]) for s, (Rr, kk, c) in zip(sols, Rs)]; ly = [[x @ (V @ Rr).T * k * kk + V @ c * k + [at[0], at[1], 0] for x in y] for y, (Rr, kk, c) in zip(ly, Rs)]
                if ro >= .5: qs = [chatter(q, r) for q in qs]
                o = look2(qs, size, w, ly, 3 if ro >= .5 else 1.2)
            o = crop(centre(o, size), size)
        except Exception as e:
            o = []; generate.err = repr(e)
        if sum(np.linalg.norm(np.diff(s["p"], axis=0), axis=1).sum() for s in o) > 500: break
    generate.last = p; return o, size
def main(gen, tag, thread="solids"):
    import argparse, time
    a = argparse.ArgumentParser(description=__doc__, epilog="\n".join(f"{k}: {v['help']} {v.get('choices') or (v['min'], v['max'])}" for k, v in PARAMS.items()), formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[], metavar="name=value"); a.add_argument("--tag", default=tag); a = a.parse_args(); kv = {}
    for s in a.set:
        k, v = s.split("=", 1)
        try: kv[k] = float(v)
        except ValueError: kv[k] = v
    for sd in range(a.seed, a.seed + a.count):
        t = time.time(); o, size = gen(sd, **kv); f = save(thread, f"{a.tag}-{sd}", o, size, sd, gen.last); print(f.name, len(o), f"{time.time() - t:.1f}s", {k: round(v, 2) if isinstance(v, float) else v for k, v in gen.last.items()}, flush=True)
if __name__ == "__main__": main(generate, "f-gen")
