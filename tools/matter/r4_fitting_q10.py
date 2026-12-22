"""q10: from the middle of every empty place, look round. Owners of the edge are counted; only what is seen is drawn."""
from r4_fitting_lib import *
from r4_fitting_q01d import lift
from skimage.feature import peak_local_max
def look(G, S, least=9., rays=1440):
    h = 1.; X, Y = np.meshgrid(np.arange(.5, S[0]), np.arange(.5, S[1])); L = -np.ones(X.shape, int)
    for i, g in enumerate(G): L[shapely.contains_xy(g, X, Y)] = i
    D = np.pad(L < 0, 1); D = distance_transform_edt(D)[1:-1, 1:-1]; pk = peak_local_max(D, min_distance=9, threshold_abs=least); a = np.arange(rays) * 2 * np.pi / rays; tree = shapely.STRtree([l for g in G for l in [g.boundary]]); far = np.hypot(*S); out = []
    for j, i in pk:
        c = np.array([i + .5, j + .5]); own, hit = [], []
        for u in a:
            e = c + far * np.array([np.cos(u), np.sin(u)]); l = LineString([c, e]); best = (far, -1, None)
            for k in tree.query(l):
                z = l.intersection(G[k].boundary)
                if z.is_empty: continue
                d = shapely.distance(z, Point(c))
                if d < best[0]: best = (d, k, c + d * np.array([np.cos(u), np.sin(u)]))
            own.append(best[1]); hit.append(best[2])
        own = np.array(own); q = np.unique(own, return_counts=True); p = q[1] / rays; out.append(dict(c=c, r=D[j, i], own=own, hit=hit, eff=float(np.exp(-(p * np.log(p)).sum())), paper=float((own < 0).mean())))
    return out
if __name__ == "__main__":
    d = pickle.load(open(W / "q01d-5.pkl", "rb")); t = things("cloth|plate"); gs = [affinity.scale(t[i]["poly"], k, k, origin=(0, 0)).simplify(.2) for i, k in zip(d["ix"], d["ks"])]; b = Soft(gs, 3.); b.x = d["x"].copy(); F = d["F"]; x, on, *_ = lift(b, F, .3273); GA = [put(gs[i], *d["x"][i]) for i in range(len(gs))]; GB = [put(gs[i], *x[i]) for i in np.flatnonzero(on)]
    e = pickle.load(open(W / "q05c.pkl", "rb")); u = things(); GC = [put(affinity.scale(u[i]["poly"], k, k, origin=(0, 0)), *y) for i, k, y in zip(e["ix"], e["ks"], e["x"])]; R = {}
    for name, G, S in (("full page", GA, F), ("least page", GB, F), ("drawer", GC, (620, 400))):
        R[name] = v = look(G, S, rays=360); w = np.array([q["r"] ** 2 for q in v]); f = np.array([q["eff"] for q in v]); print(name, "| blanks", len(v), "| largest radius", round(max(q["r"] for q in v)), "| owners, by area", round((w * f).sum() / w.sum(), 1), "| five largest (radius, owners, share open to the paper)", [(round(q["r"]), round(q["eff"], 1), round(q["paper"], 2)) for q in sorted(v, key=lambda q: -q["r"])[:5]], flush=True)
    v = sorted(look(GB, F, least=9., rays=2880), key=lambda q: -q["r"]); seen = []
    for q in v:
        o, H = q["own"], q["hit"]; run = []
        for k in range(len(o) + 1):
            k %= len(o); ok = o[k] >= 0 and (not run or (o[k] == run[-1][0] and np.linalg.norm(H[k] - run[-1][1]) < 4 + .02 * np.linalg.norm(H[k] - q["c"])))
            if ok: run.append((o[k], H[k]))
            else:
                if len(run) > 3: seen.append(np.array([z[1] for z in run]))
                run = [(o[k], H[k])] if o[k] >= 0 else []
        if len(run) > 3: seen.append(np.array([z[1] for z in run]))
    zone = unary_union([LineString(s).buffer(.9) for s in seen]); o = []; tot = 0
    for g in GB:
        for c in rings(g):
            tot += LineString(c).length; o += [z for z in clip(c, zone) if LineString(z).length > 2]
    print("seen from the blanks:", round(sum(LineString(z).length for z in o) / tot, 2), "of all outline, from", len(v), "places"); save(T, "q10-only-what-the-empty-sees", [dict(p=z + [25, 25], w=.45) for z in o], (round(F[0] + 50), round(F[1] + 50)), 5, dict(places=len(v)), px=2400)
