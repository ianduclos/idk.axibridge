"""solids2: cloths hang on nails, one behind another. Stiff plates go through all of them, each takes exactly the room it needs,
and the cloths sag again without what they lost. Some plates stop on their way. Only edges are drawn: calm where scissors cut,
ragged where something went through, exact where a plate stands. A plate that is not drawn is known because the pen, which would
have to pass behind it, goes round it instead.

    .local/gesture/.venv/bin/python tools/matter/solids2_gen.py --seed 1 --count 12 --set plate=round --set layers=3
Offline, deterministic. A parameter left at "seed" is chosen by the seed. Nothing is picked or repaired by hand.
By matter-o3 (the passing: solids2_o_pass.py, solids2_o_tear.py) and matter-f5 (going round: solids2_f1.py, solids2_f3.py).
"""
import os; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
from solids2_f3 import *

PARAMS = {
    "plate": dict(default="seed", choices=["drawn", "round"], help="A plate that stopped: drawn exactly, or not drawn, with the cloth's edges going round it."),
    "layers": dict(default="seed", min=1, max=4, help="How many cloths hang behind one another."),
    "passed": dict(default="seed", min=0, max=6, help="How many plates went all the way through and are gone."),
    "stopped": dict(default="seed", min=0, max=3, help="How many plates stopped on the way and still stand there."),
    "big": dict(default="seed", min=.3, max=1.6, help="How big the plates are; at 1 a plate is about as high as the cloth."),
    "thick": dict(default="seed", min=.03, max=.4, help="How thick the plates are."),
    "turning": dict(default="seed", min=0., max=3., help="How much a plate turns on its way; 0 punches its own outline, more tears wide."),
    "nails": dict(default="seed", min=2, max=12, help="How many nails hold each cloth. What no nail holds any more is gone."),
    "side": dict(default="seed", min=-1., max=1., help="From how far to the side you look; at 0 the cloths are flat in front of you."),
    "near": dict(default="seed", min=.8, max=2.4, help="How near you stand; over about 1.05 it leaves the sheet."),
}
def pick(r, v, p): return v[int(r.choice(len(v), p=p))]
def draws(r):
    """what the seed prefers: one plate that stands there, one or two that are gone, seen nearly from the front. Many small losses only scatter the sheet."""
    return dict(plate=pick(r, ["drawn", "round"], [.5, .5]), layers=int(pick(r, [1, 2, 3], [.12, .48, .4])), passed=int(pick(r, [0, 1, 2], [.12, .56, .32])), stopped=int(pick(r, [0, 1, 2], [.1, .68, .22])), big=U_(r, .75, 1.3), thick=U_(r, .08, .3),
                turning=U_(r, .5, 2.4), nails=int(r.integers(6, 10)), side=float(np.clip(r.normal() * .16, -.5, .5)), near=float(pick(r, [U_(r, .94, 1.06), U_(r, 1.1, 1.3), U_(r, 1.45, 1.95)], [.35, .43, .22])))
def settle_(given, draw):
    out = {}
    for k in given:
        if k not in PARAMS: raise KeyError(f"unknown parameter {k}; choose from {', '.join(PARAMS)}")
    for k, d in PARAMS.items():
        v = given.get(k, "seed"); v = draw[k] if v == "seed" else v
        if "choices" in d:
            if v not in d["choices"]: raise ValueError(f"{k} must be one of {d['choices']}")
        else: v = type(d["max"])(min(max(float(v), d["min"]), d["max"]))
        out[k] = v
    return out
def plate_at(a, t, sz, pose):
    """the plate itself, where it stopped"""
    c = np.asarray(pose[1], np.float32); m = SP.Solid(W.room(a, t, [(pose[0], np.zeros(3))], size=sz), 1.6 * max(sz, .6) + t, 130); m.crz = [x + c for x in m.creases()]; m.v = m.v + c; return m
def length(o): return sum(np.linalg.norm(np.diff(s["p"], axis=0), axis=1).sum() for s in o)
def sheet_(r, p):
    cs = []
    for i in range(p["layers"]):
        c = wide(np.random.default_rng(int(r.integers(1 << 30))), 0., nails_=p["nails"]); c.X += [r.normal() * .35 * (i > 0), r.normal() * .3 * (i > 0), -.5 * i]; cs.append(c)
    stand = []
    for j in range(p["stopped"] + p["passed"]):
        s = j < p["stopped"]; c = spot(r, cs[0]); d = np.array([r.normal() * .5, r.normal() * .5, -1.]); d /= np.linalg.norm(d); a = SP.outline(r, "soft|cut|soft|cut|arch"); t = float(np.clip(p["thick"] * np.exp(r.normal() * .3), .03, .45)); sz = p["big"] * U_(r, .75, 1.2)
        po = W.path(r, rrot(r), c - d * 1.2, p["turning"] * U_(r, .7, 1.2), 2.6, 60, away=d, hinge=r.normal(size=3) * .3)
        if s: po = po[:int(r.integers(30, 42))]; stand.append(plate_at(a, max(t - .012, .02), sz, po[-1]))
        nd = W.room(a, t, po, size=sz)
        for c in cs: tear(c, nd, 0 if s else 900)      # a plate that still stands there holds the cloth up
    M = rotm(0, 0, 0) if not p["side"] else np.array([[np.cos(p["side"]), 0, np.sin(p["side"])], [0, 1, 0], [-np.sin(p["side"]), 0, np.cos(p["side"])]])
    for c in cs: c.X = c.X @ M.T
    live = [c for c in cs if len(c.T0)]
    if not live: return []
    X = np.vstack([c.X[np.unique(c.w[c.T0])] for c in live]); lo, hi = X[:, :2].min(0), X[:, :2].max(0); k = p["near"] * min(300 / (hi[0] - lo[0]), 218 / (hi[1] - lo[1])); at = np.array([150, 109]) - (lo + hi) / 2 * k
    return ink_([body_(c, k, at) for c in live], [SP.place3(m, M, k, [at[0], at[1], 0]) for m in stand], p["plate"] == "round")
def ink_(bs, qs, round_, eps=1.4):
    Hc = Hits(SP.joined(bs), S, .3); Hp = Hits(SP.joined(qs), S, .3) if qs else None; H = Hits(SP.joined(bs + qs), S, .3); o = []; N = []
    R = Rings([np.c_[gaussian_filter1d(q[:-1], 2.2, axis=0, mode="wrap")] for q in mask_rings(Hp.mask, .3) if len(q) > 30]) if qs and round_ and Hp.mask.any() else None
    for b in bs:
        for i in b.c.p:
            if H.front(b.v[i][None], 3.)[0] == 0: N.append(b.v[i][:2]); o += nails(b, [i])
    T = cKDTree(np.array(N)) if N else None; lines = []
    for b in bs:
        for p in b.open():
            p = round3(p, .7)
            if len(p) < 6: continue
            for l, x in runs(p, np.minimum(med(behind(Hc if R else H, p, eps), 3), 1)):
                if l or len(x) < 6: continue
                lines += detour(x, med(Hp.front(x, eps) > 0, 3).astype(bool), R) if R else [x[:, :2]]
    for x in lines:   # a crumb stays only where a nail holds it
        if np.linalg.norm(np.diff(x, axis=0), axis=1).sum() > 14 or (T is not None and T.query(x)[0].min() < 5): o += st([x], .4)
    if not round_:
        for q in qs:
            for c in q.crz + q.silhouette([0, 0, 1]):
                c = resample(c, .4)
                for l, x in runs(c, np.minimum(med(W.behind(H, c, eps), 3), 1)):
                    if l == 0 and len(x) > 6: o += st([x], .4)
    return SG.once(o, S)
def generate(seed, **params):
    """-> strokes, size. A sheet with less than 900 mm of line is hung again, from the same seed. So changing a parameter
    can bring up another sheet instead of the same one changed: compare `again` in generate.last before you compare two images."""
    for go in range(4):
        r = np.random.default_rng((seed, go)); p = settle_(params, draws(r))
        try: o = crop(sheet_(r, p), S)
        except (ValueError, IndexError) as e: o = []; generate.err = repr(e)
        if length(o) > 900: break
    generate.last = {**p, "again": go}; return o, S
if __name__ == "__main__":
    import argparse
    a = argparse.ArgumentParser(description=__doc__, epilog="\n".join(f"{k}: {v['help']} {v.get('choices') or (v['min'], v['max'])}" for k, v in PARAMS.items()), formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--seed", type=int, default=1); a.add_argument("--count", type=int, default=1); a.add_argument("--set", action="append", default=[], metavar="name=value"); a.add_argument("--name", default="o-gen"); a = a.parse_args(); kv = {}
    for s in a.set:
        k, v = s.split("=", 1)
        try: kv[k] = float(v)
        except ValueError: kv[k] = v
    for sd in range(a.seed, a.seed + a.count):
        t = time.time(); o, size = generate(sd, **kv); save("solids2", f"{a.name}-{sd}", o, size, sd, generate.last); print(sd, len(o), f"{length(o):.0f}mm {time.time() - t:.1f}s", {k: round(v, 2) if isinstance(v, float) else v for k, v in generate.last.items()}, flush=True)
