"""Collects the outlines of solids that older generators' drawings would be (from the drawings already in the caches), once,
into context2_o_bodies.npz, so that the shared generator need not run ten generators to drop five things."""
from context2_o_plough import *
import pickle, glob, time
from skimage.measure import find_contours, approximate_polygon
from shapely.geometry import Polygon
MK = ["nottext", "volume", "xray", "contraption", "outsider", "loose", "vectors", "unlikely", "thread", "liquid"]


def main():
    R = Path(__file__).resolve().parents[2] / ".local/matter/out"; fs = sorted({Path(f).name: f for d in ("context2/cache-o", "context/cache-o", "context/cache_f", "context/cache-f") for f in glob.glob(str(R / d / "*.pkl"))}.items())
    t = time.time(); out = []; names = []
    for n, f in fs:
        if n.split("-")[0].replace("_gen", "") not in MK or time.time() - t > 55: continue
        P = pickle.loads(Path(f).read_bytes())[0]; r = rg(len(out))
        try: P = C.fit([A(p.get("p") if isinstance(p, dict) else p, float)[:, :2] for p in P], (8, 8, 108, 108))
        except Exception: continue
        for close in (1.8, 4.):
            m = region_of(P, (116, 116), close, step=.25); l, k = label(m)
            if not k: continue
            m = np.pad(l == 1 + int(np.argmax(np.bincount(l.ravel())[1:])), 2); q = max(find_contours(gf(m.astype(float), 1.5), .5), key=len)[:, ::-1] * .25; g = Polygon(q).buffer(0)
            if g.geom_type != "Polygon": g = max(g.geoms, key=lambda x: x.area)
            full = g.area / g.convex_hull.area; b = g.bounds; long = max(b[2] - b[0], b[3] - b[1]); thick = 2 * edt(m).max() * .25 / long
            if .38 < full < .84 and .2 < thick < .62 and long > 25:          # has bays, and somewhere is wide enough to be empty in
                q = approximate_polygon(A(g.exterior.coords), .12); q = (q - q.mean(0)) / long; out.append(q.astype(np.float32)); names.append(f"{n[:-4]} close {close}"); break
    np.savez_compressed(Path(__file__).with_suffix(".npz"), names=np.array(names), n=[len(q) for q in out], q=np.vstack(out)); print(len(fs), "drawings,", len(out), "bodies", round(time.time() - t, 1), "s")
    go("13-the-bodies", [q * 21 + [18 + 24 * (i % 12), 16 + 23 * (i // 12)] for i, q in enumerate(out[:108])], pen=.3)


if __name__ == "__main__": main()
