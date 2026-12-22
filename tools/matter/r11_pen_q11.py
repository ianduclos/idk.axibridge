"""The errands make rooms; one thread sews the rooms one after another, each to and fro along its own length. The walls set the row, the row sets the colour."""
from r11_pen_errands import *
from r11_pen_q07 import scan, threaded
from shapely import affinity
def rooms(E, W, H, room=1.5, least=900, m=20, outer=False):
    walls = shapely.union_all([shapely.LineString(q[::3]).buffer(room) for q in E if len(q) > 6]); g = shapely.box(m, m, W - m, H - m).difference(walls); out = []
    for k in getattr(g, "geoms", [g]):
        k = k.buffer(-3).buffer(3); k = max(getattr(k, "geoms", [k]), key=lambda v: v.area)
        if k.area > least and (outer or not k.intersects(shapely.box(m, m, W - m, H - m).exterior.buffer(1))): out.append(k)
    return out
def longways(k): p = A(k.minimum_rotated_rectangle.exterior.coords); e = np.diff(p[:3], axis=0); v = e[np.argmax(np.hypot(*e.T))]; return np.degrees(np.arctan2(v[0], v[1]))
def sew(ks, pitch, lean=0.):
    "Pieces of one thread through each geometry in turn, along its own long side."
    for k in ks:
        a = longways(k) + lean; c = A(k.centroid.coords[0]); z = np.radians(-a); M = A([[np.cos(z), np.sin(z)], [-np.sin(z), np.cos(z)]])
        for p in scan(affinity.rotate(k, a, origin=tuple(c)), pitch): yield (p - c) @ M + c
def near(ks):
    "Each room, then the nearest one not yet sewn."
    ks = sorted(ks, key=lambda k: k.centroid.x); out = [ks.pop(0)]
    while ks: k = min(ks, key=lambda v: v.distance(out[-1]) * 3 + v.centroid.distance(out[-1].centroid)); ks.remove(k); out.append(k)
    return out
if __name__ == "__main__":
    W, H = 900, 640; seed = int(sys.argv[2]); r = np.random.default_rng(seed); pl = []
    while len(pl) < 15:
        q = r.uniform([40, 40], [W - 40, H - 40])
        if all(np.hypot(*(q - k)) > 128 for k in pl): pl.append(q)
    legs, wear = errands(A(pl), W, H, 60, seed, takes=3., refuse=.5, room=12., reach=330., easy=.35, rough=.8); E = [q for _, q in legs]; ks = rooms(E, W, H, ); ks = near(ks)
    pc = list(sew(ks, 1.05)); ln = A([arc(p)[-1] for p in pc]); print(len(legs), len(ks), [int(k.area / 100) for k in ks], round(ln.sum() / 1000)); P = float(sys.argv[3]); had = np.cumsum(ln); pc = [p for p, a in zip(pc, had) if a < 1000 * float(sys.argv[4])]   # the thread runs out
    s = threaded(pc, [(YELLOW, .27 * P), (RED, .22 * P), (None, .13 * P), (CYAN, .22 * P), (BLUE, .16 * P)], .8) + [dict(p=res(q, 1.), w=.4, c=INK) for q in E]; draw(s, (W, H), 1500).save(WORK / f"try-q11-{seed}.jpg")
    if sys.argv[1] == "save": put("q11-sewn-rooms", s, (W, H), "black errands leave rooms; one thread sews the rooms one after another, and since its colour depends on distance, the walls decide where the colours fall; the thread is so long and no longer")
