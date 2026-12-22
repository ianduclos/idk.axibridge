"""The long stick, as a thing with length, weight and spring. Start far away, end close."""
from r13_marden_lib import *
from r13_marden_3 import corner
def plan(W, H, seed, long, hug, most): return corner(W, H, (W * .12, H * .2), long, seed, hug=hug, most=most)
@nb.njit(cache=True)
def _swing(G, dt, w0, z, mu):
    "A tip on a spring behind the grip, with dry friction on the paper."
    n = len(G); P = np.zeros((n, 2)); p = G[0].copy(); v = np.zeros(2)
    for i in range(n):
        f = w0 * w0 * (G[i] - p); s = np.hypot(v[0], v[1])
        if s < 1. and np.hypot(f[0], f[1]) < mu: v[:] = 0.
        else: v += dt * (f - 2 * z * w0 * v - (mu * v / max(s, 1.)))
        p = p + dt * v; P[i] = p
    return P
def pitch_(L): return .9 * (2.4 / L) ** 2          # Hz (above 25 it counts as stiff): a rod held at one end, first bending mode goes with 1 / length squared
def stick(path, L, v=300., seed=0, z=.09, mu=60., shake=.55, dt=.002):
    """Draw `path` with a stick of L metres. The grip follows the path at v mm/s, easing a little at corners; what the hand trembles is magnified by the lever. Returns the drawn line and the grip's."""
    r = np.random.default_rng(seed); g = res(path, v * dt); g = smooth(g, 18); n = len(g); t = nd.gaussian_filter1d(r.normal(0, 1, (n, 2)), .12 / dt, axis=0); t /= t.std(0); g = g + t * shake * L * 1.6
    return _swing(g, dt, 2 * np.pi * min(25., pitch_(L)), z, mu)[::3], g
def test():
    for L in (2.4, 1.2, .6):
        G = np.zeros((6000, 2)); G[:, 0] = 100.; G[0] = 0; P = _swing(G, .002, 2 * np.pi * pitch_(L), .05, 0.); x = P[:, 0] - 100; c = np.flatnonzero((x[:-1] < 0) & (x[1:] >= 0)); print("stick", L, "m: should ring at", round(pitch_(L), 2), "Hz, rings at", round(1 / (np.diff(c).mean() * .002), 2), "first overshoot", round(x.max()), "of 100")
def x09_start_far_end_close():
    "One angular line, decided beforehand and never drawn. First a stick of two metres and a half tries it with a marker; then shorter sticks and finer pens, each only where nobody has yet come near enough."
    W, H = 760, 560; T_ = plan(W, H, 21, (70, 460), 40, 60); q = res(T_, 1.); o = []; have = None
    for L, w, c, tol, v in ((2.5, 3., INK, 0, 300), (1.25, 1.6, BLUE, 9., 300), (.6, .8, RED, 4.5, 260), (.14, .35, INK, 1.6, 150)):
        if have is None: todo = [q]
        else:
            m = cKDTree(np.vstack(have)).query(q)[0] > tol; m = nd.binary_closing(m, iterations=12); e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); todo = [q[max(0, a - 6):b + 6] for a, b in zip(e[::2], e[1::2]) if b - a > 5]
        s = [stick(p, L, v, seed=len(o) + k)[0] for k, p in enumerate(todo)]; o += [dict(p=res(p, .7), w=w, c=c) for p in s if len(p) > 3]; have = (have or []) + [res(p, .5) for p in s if len(p) > 3]; d = cKDTree(np.vstack(have)).query(q)[0]; print("stick", L, "pieces", len(todo), "share still off by >1.6 mm:", round(float((d > 1.6).mean()), 2))
    return keep(o, lambda p: (p[:, 0] > 0) & (p[:, 0] < W) & (p[:, 1] > 0) & (p[:, 1] < H)), (W, H)
def zigzag(face, turn, gap):
    "One line to and fro across a polygon: its widest run on every row, joined at the ends."
    from shapely import affinity; from shapely.geometry import LineString
    g = affinity.rotate(face, -np.degrees(turn), origin=(0, 0)); x0, y0, x1, y1 = g.bounds; o = []; k = 1
    for y in np.arange(y0 + gap / 2, y1, gap):
        q = g.intersection(LineString([(x0 - 1, y), (x1 + 1, y)])); ps = [A(l.coords) for l in getattr(q, "geoms", [q]) if l.geom_type == "LineString" and l.length > 1.5]
        if ps: p = max(ps, key=lambda p: abs(p[1, 0] - p[0, 0])); o.append(p[np.argsort(p[:, 0])][::k]); k = -k
    return np.vstack(o) @ A([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]]) if len(o) > 1 else None
def n09_from_where_you_stand():
    "Rooms to be hatched, all in the same way, by somebody who stands at the lower left corner. What is near is done with a short stick. The farther away a room is, the longer the stick has to be, and the more the stick decides."
    from r13_marden_4 import rooms
    W, H = 760, 560; a = corner(W, H, (120, 90), (70, 430), 14, hug=44, most=60); b = corner(W, H, np.clip(a[-1], 6, [W - 6, H - 6]), (120, 520), 31, hug=80, most=18); F = rooms([a, b], W, H, 150.); r = np.random.default_rng(3); o = []
    for f in sorted(F, key=lambda f: -f.area):
        q = A(f.minimum_rotated_rectangle.exterior.coords); e = np.diff(q, axis=0)[:2]; l = np.hypot(*e.T); d = e[l.argmax()] if r.random() < .6 else e[l.argmin()]; c = A(f.representative_point().coords[0]); far = np.hypot(c[0], H - c[1]) / np.hypot(W, H); z = zigzag(f, np.arctan2(d[1], d[0]), 3.2)
        if z is None: continue
        o.append((far, dict(p=res(stick(z, .3 + 1.75 * far, 260., seed=len(o), mu=250., z=.12, shake=.4)[0], .6), w=.8, c=INK)))
    print(len(o), "rooms", [round(f, 2) for f, _ in o][:8]); return limit(keep([s for _, s in o], lambda p: (p[:, 0] > 0) & (p[:, 0] < W) & (p[:, 1] > 0) & (p[:, 1] < H)), W, H, 5), (W, H)
if __name__ == "__main__":
    if "test" in sys.argv: test()
    run(globals())
