from r17_free_carbon import *
from r17_free_lift import lift
from r17_free_grip import one, area, SC
import pickle, time
def foldg(g, n, rng, least=60.):
    "folded() for any outline."
    P = [(q, np.eye(3)[:2], 0) for q in shapely.get_parts(g) if q.geom_type == "Polygon" and q.area > 2]
    for k in range(n):
        U = shapely.union_all([a.buffer(.02) for a, _, _ in P], grid_size=.01); c = A(U.centroid.coords[0]); e = shapely.get_coordinates(U.minimum_rotated_rectangle); l = np.hypot(*np.diff(e, axis=0).T); i = int(np.argmax(l[:2])); lg = e[i + 1] - e[i]
        if l[i] < least: break
        an = np.arctan2(lg[1], lg[0]) + np.pi / 2 + rng.normal(0, .45); o = c + lg * rng.normal(0, .13); d = A([np.cos(an), np.sin(an)]); nn = A([-d[1], d[0]]); H = shapely.Polygon([o - d * 3000, o + d * 3000, o + d * 3000 + nn * 3000, o - d * 3000 + nn * 3000]); R = refl(o, an); st, mv = [], []
        for a, M, z in P:
            for q in shapely.get_parts(a.difference(H)):
                if q.geom_type == "Polygon" and q.area > .5: st.append((q, M, z))
            for q in shapely.get_parts(a & H):
                if q.geom_type == "Polygon" and q.area > .5: mv += [(f, comp(M, R), z) for f in shapely.get_parts(shapely.set_precision(shapely.Polygon(ap(R, shapely.get_coordinates(q.exterior))), .002)) if f.geom_type == 'Polygon' and f.area > .5]
        top = max([z for *_, z in mv], default=0); P = [(a, M, top - z) for a, M, z in mv] + [(a, M, z + top + 1) for a, M, z in st]
    zs = {z: i for i, z in enumerate(sorted({z for *_, z in P}))}; return [(a, M, zs[z]) for a, M, z in P]
if __name__ == "__main__":
    t0 = time.time(); rng = np.random.default_rng(int(sys.argv[1])); g = area(one(int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), (297, 210), len(sys.argv) > 5)); print(g.bounds, g.area); S = []
    for col, w, met, reach, amp, nf in [("#B3A23C", .7, 40, 14, 26, 4), ("#C24A2C", .5, 70, 20, 17, 5), ("#2B2347", .4, 60, 9, 12, 5)]:
        P = foldg(g, nf, rng); b = shapely.union_all([a.buffer(.02) for a, *_ in P], grid_size=.01).bounds; p, pr = scrub((b[0], b[1], b[2] - b[0], b[3] - b[1]), met, rng, amp=amp, turn=90); hx, hy = b[0] + (b[2] - b[0]) * rng.uniform(.15, .85), b[1] + (b[3] - b[1]) * rng.uniform(.15, .85); R_ = .34 * np.hypot(b[2] - b[0], b[3] - b[1]); h_ = np.hypot(p[:, 0] - hx, p[:, 1] - hy) / R_; pr = pr + .16 - .75 * np.exp(-h_ ** 3); s = lift(carbon(P, p, pr, reach, w, col, L.A2), 2); print(col, "pieces", len(P), "layers", max(z for *_, z in P) + 1, "packet", [round(v) for v in (b[2] - b[0], b[3] - b[1])], len(s), km(s), round(time.time() - t0)); S += s
    Path(SC + "c4-" + "-".join(sys.argv[1:3]) + ".pkl").write_bytes(pickle.dumps(S)); P_ = np.vstack([q["p"] for q in S]); print(P_.min(0), P_.max(0)); print(L.look("c4-" + "-".join(sys.argv[1:3]), S, T), round(time.time() - t0))
