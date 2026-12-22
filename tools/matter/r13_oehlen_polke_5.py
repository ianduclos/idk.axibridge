"""Chemistry on wires. Liesegang (1896): two salts meeting in a gel do not leave a smooth trace but bands, at distances that grow by a constant factor. Here the gel is a drawn line."""
from r13_oehlen_polke_3 import *
import numba as nb
@nb.njit(cache=True)
def tube(n, steps, a0, b0, dt, Da, Db, sat, k, grow):
    "One tube: A comes in at the left end into a gel holding B. Product a*b; above `sat`, it starts to fall out, and goes on falling where some lies already. Returns the precipitate."
    a = np.zeros(n); b = np.full(n, b0); c = np.zeros(n); p = np.zeros(n); a[0] = a0
    for t in range(steps):
        a2 = a.copy(); b2 = b.copy(); c2 = c.copy()
        for i in range(1, n - 1): a2[i] += dt * Da * (a[i - 1] - 2 * a[i] + a[i + 1]); b2[i] += dt * Db * (b[i - 1] - 2 * b[i] + b[i + 1]); c2[i] += dt * Db * (c[i - 1] - 2 * c[i] + c[i + 1])
        b2[0] = b2[1]; c2[0] = c2[1]; a2[0] = a0; a2[-1] = a2[-2]; b2[-1] = b2[-2]; c2[-1] = c2[-2]
        for i in range(n):
            r = dt * k * a2[i] * b2[i]; r = min(r, a2[i], b2[i]); a2[i] -= r; b2[i] -= r; c2[i] += r
            near = p[i]
            if c2[i] > sat or (near > 0 and c2[i] > .0): z = min(c2[i], dt * grow * (c2[i] if c2[i] <= sat or p[i] > 0 else c2[i] * 5)); c2[i] -= z; p[i] += z
        a[:] = a2; b[:] = b2; c[:] = c2
    return p
def bands(n=700, steps=400000, **k):
    d = dict(a0=30., b0=1., dt=.2, Da=1., Db=.6, sat=.35, k=1., grow=.5); d.update(k); return tube(n, steps, *(d[z] for z in ("a0", "b0", "dt", "Da", "Db", "sat", "k", "grow")))
def meetings(gel, salt, step=.5):
    "For every gel line: the places along it (mm) where a salt line crosses."
    t = shapely.STRtree([shapely.LineString(p) for p in salt]); L = [shapely.LineString(p) for p in salt]; o = []
    for p in gel:
        g = shapely.LineString(p); x = []
        for i in t.query(g):
            c = shapely.intersection(g, L[i]); x += [g.project(q) for q in getattr(c, "geoms", [c]) if q.geom_type == "Point"]
        o.append(np.sort(x))
    return o
def react(gel, salt, q=1.17, first=2.2, fill=.42, far=1e9, keep_=0.):
    """What falls out on the gel lines. From each meeting a front runs both ways and leaves bands at first*q^n, each `fill` of the gap long (law checked with tube()). Two fronts stop where they meet.
    A gel line nobody meets stays blank."""
    o = []
    for p, x in zip(gel, meetings(gel, salt)):
        if not len(x): continue
        p = res(p, .4); L = arc(p); i = np.clip(np.searchsorted(x, L), 1, max(1, len(x) - 1)); d = np.abs(L - x[np.clip(i, 0, len(x) - 1)]) if len(x) > 1 else np.abs(L - x[0])
        if len(x) > 1: d = np.minimum(d, np.abs(L - x[i - 1]))
        n = np.log(np.maximum(d, 1e-6) / first) / np.log(q); on = ((n % 1) < fill) & (d < far) | (d < first); e = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])); o += [p[a:b] for a, b in zip(e[::2], e[1::2]) if b - a > 1]
    return o
from r13_oehlen_polke_4 import paper, calm
def n10_what_it_met():
    """A line reacts with the rows it crosses: from each crossing a front runs along the row and leaves bands, each further from the last by the same factor. The line itself is not drawn, and rows it never met stay blank."""
    W, H = 700, 520; r = np.random.default_rng(2); salt = [p for k, b in enumerate([(40, 40, 380, 300), (300, 200, 370, 290)]) for p in hand("dance_thrusting", 11 + k, 5., b)]; x = np.linspace(8, W - 8, 900); gel = [np.c_[x, y + 5 * np.sin(x / 130 + y / 60)] for y in np.arange(12, H - 8, 5.2)]
    return [dict(p=p, w=1.4, c=INK) for p in react(gel, salt, 1.3)], (W, H), (200, 220, 180, 130)
def g02_temper():
    """The outburst and its own calmed version, drawn as two inks that react where they cross. What is left of the temper is what the calm let fall out."""
    W, H = 720, 720; q = paper(W, H, 190, 72, 5, n=22); salt = [calm(p, lambda z: np.full(len(z), .8), reach=1100) for p in q]
    return clip([dict(p=p, w=1.1, c=INK) for p in react(q, salt, 1.22)] + [dict(p=p, w=.7, c=RED) for p in salt], W, H, 6), (W, H), (200, 220, 180, 130)
if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        t = time.time(); p = bands(); m = p > .1 * p.max(); e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0])); c = (e[::2] + e[1::2]) / 2; print("bands at", c.round(1)); print("ratios", (c[1:] / c[:-1]).round(3)); print("widths", e[1::2] - e[::2], round(time.time() - t, 1), "s")
    else: run(globals())
