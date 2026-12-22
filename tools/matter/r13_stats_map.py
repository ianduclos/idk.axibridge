"""A map of the drawings already made, used only to find what was never drawn. Usage: map.py part i n | holes
Not a judge: no drawing gets a rank, only empty places are read."""
from r13_stats_lib import *
import glob
N = ["ink", "lifts", "longest", "bend", "corners", "oneway", "spread", "lumps", "void", "crowd", "along", "again"]
def look_at(p):
    d = json.loads(Path(p).read_text()); W, H = d["size"]; q = [A(s["p"], float) for s in d["strokes"] if len(s["p"]) > 1]
    if not q or W * H < 100: return None
    k = np.sqrt(W * H) / 250; ln = A([np.hypot(*np.diff(x, axis=0).T).sum() for x in q]) / k; L = ln.sum()
    if L < 50: return None
    st = max(1.5, L / 25000); q = [res(x / k, st) for x, l in zip(q, ln) if l > st]
    if not q: return None
    v = np.vstack([np.diff(x, axis=0) for x in q]); m = np.vstack([(x[1:] + x[:-1]) / 2 for x in q]); a = np.arctan2(v[:, 1], v[:, 0]); t = np.concatenate([(np.diff(np.arctan2(*np.diff(x, axis=0).T[::-1])) + np.pi) % (2 * np.pi) - np.pi for x in q if len(x) > 2] or [np.zeros(1)])
    g = np.zeros((25, 25)); np.add.at(g, (np.clip(m[:, 1] / (H / k) * 25, 0, 24).astype(int), np.clip(m[:, 0] / (W / k) * 25, 0, 24).astype(int)), 1); o = np.pad(g > 0, 1, constant_values=True); e = nd.distance_transform_edt(~o).max()
    r = np.random.default_rng(0); i = r.choice(len(m), min(len(m), 1500), replace=False); kt = cKDTree(m); nb_ = kt.query_ball_point(m[i], 6.); c = []; al = []
    for j, z in zip(i, nb_):
        z = A(z); z = z[np.abs(z - j) > 12]; c.append(len(z))
        if len(z): al.append(np.cos(2 * (a[z] - a[j])).mean())
    s = letters(t + r.normal(size=len(t)) * 1e-9, 6) if len(t) > 50 else None; ag = 0.
    if s is not None: w = [tuple(s[x:x + 6]) for x in range(0, len(s) - 6)]; ag = 1 - len(set(w)) / len(w)
    return [np.log(L), np.log(len(ln)), ln.max() / L, np.abs(t).mean() / st, (np.abs(t) > .8).mean(), np.hypot(np.cos(2 * a).mean(), np.sin(2 * a).mean()), (g > 0).mean(), g.std() / g.mean(), e, np.log(1 + np.mean(c) * st), np.mean(al) if al else 0, ag]
def files(): return [p for p in sorted(glob.glob(str(OUT / "*/all/*.json"))) if "r13-" not in p and Path(p).stat().st_size < 6e6]
if __name__ == "__main__":
    if sys.argv[1] == "part":
        i, n = int(sys.argv[2]), int(sys.argv[3]); R = []; t0 = time.time()
        for p in files()[i::n]:
            if time.time() - t0 > 100: print("stopped by the clock"); break
            try: f = look_at(p)
            except Exception as e: f = None
            if f and np.isfinite(f).all(): R.append((p, f))
        (WORK / f"map{i}.pkl").write_bytes(pickle.dumps(R)); print(i, len(R), "of", len(files()[i::n]), round(time.time() - t0), "s")
    else:
        from itertools import combinations, product
        R = sum([pickle.loads(p.read_bytes()) for p in sorted(WORK.glob("map?.pkl"))], []); F = A([f for _, f in R]); K = np.argsort(np.argsort(F, 0), 0) / len(F); lv = np.digitize(K, [1 / 3, 2 / 3]); print(len(R), "drawings")
        w = ["low", "mid", "high"]; E = []
        for t in combinations(range(len(N)), 3):
            for c in product(range(3), repeat=3):
                ok = [lv[:, x] == y for x, y in zip(t, c)]
                if not (ok[0] & ok[1] & ok[2]).any():
                    pr = [(ok[a] & ok[b]).sum() for a, b in ((0, 1), (0, 2), (1, 2))]; ex = min(pr); E.append((ex, pr, [f"{w[y]} {N[x]}" for x, y in zip(t, c)]))
        E.sort(key=lambda x: -x[0]); print(len(E), "empty threes; those whose pairs have met most often:")
        for e in E[:25]: print(e)
