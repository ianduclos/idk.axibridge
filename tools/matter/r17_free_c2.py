from r17_free_carbon import *
from r17_free_grip import one, area, SC
import pickle, time
def foldg(g, n, rng, least=60.):
    "folded() for any outline."
    P = [(q, np.eye(3)[:2], 0) for q in shapely.get_parts(g) if q.geom_type == "Polygon" and q.area > 2]
    for k in range(n):
        U = unary_union([a for a, _, _ in P]); c = A(U.centroid.coords[0]); e = shapely.get_coordinates(U.minimum_rotated_rectangle); l = np.hypot(*np.diff(e, axis=0).T); i = int(np.argmax(l[:2])); lg = e[i + 1] - e[i]
        if l[i] < least: break
        an = np.arctan2(lg[1], lg[0]) + np.pi / 2 + rng.normal(0, .45); o = c + lg * rng.normal(0, .13); d = A([np.cos(an), np.sin(an)]); nn = A([-d[1], d[0]]); H = shapely.Polygon([o - d * 3000, o + d * 3000, o + d * 3000 + nn * 3000, o - d * 3000 + nn * 3000]); R = refl(o, an); st, mv = [], []
        for a, M, z in P:
            for q in shapely.get_parts(a.difference(H)):
                if q.geom_type == "Polygon" and q.area > .5: st.append((q, M, z))
            for q in shapely.get_parts(a & H):
                if q.geom_type == "Polygon" and q.area > .5: mv.append((shapely.Polygon(ap(R, shapely.get_coordinates(q.exterior))), comp(M, R), z))
        top = max([z for *_, z in mv], default=0); P = [(a, M, top - z) for a, M, z in mv] + [(a, M, z + top + 1) for a, M, z in st]
    zs = {z: i for i, z in enumerate(sorted({z for *_, z in P}))}; return [(a, M, zs[z]) for a, M, z in P]
if __name__ == "__main__":
    t0 = time.time(); rng = np.random.default_rng(3); g = area(one(765, 0, 560, (297, 205))); print(g.bounds, g.area); S = []
    for col, w, met, reach, amp, nf in [("#D08A2E", .5, 34, 9, 24, 4), ("#8A2032", .5, 42, 7, 15, 5), ("#123F4C", .4, 46, 5, 11, 5)]:
        P = foldg(g, nf, rng); b = unary_union([a for a, *_ in P]).bounds; p, pr = scrub((b[0], b[1], b[2] - b[0], b[3] - b[1]), met, rng, amp=amp, turn=90); s = carbon(P, p, pr, reach, w, col, L.A2); print(col, "pieces", len(P), "layers", max(z for *_, z in P) + 1, "packet", [round(v) for v in (b[2] - b[0], b[3] - b[1])], len(s), km(s), round(time.time() - t0)); S += s
    Path(SC + "c2.pkl").write_bytes(pickle.dumps(S)); print(show("c2", S, T, boxes=[(200, 270, 60, 45), (430, 120, 60, 45), (330, 250, 60, 45)]), round(time.time() - t0))
