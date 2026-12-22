"""One drawing, two half brains; then an aura that crosses one of them."""
from r13_eye_brain import *
from skimage.graph import MCP_Geometric
def base(): return hand("dance_thrusting", 4, 5., (20, 20, 660, 470)) + hand("trail_miner", 2, 3., (330, 60, 370, 400)), (720., 520.)
def inside(q, size, m=8.):
    o = []
    for p in q:
        k = (p[:, 0] > m) & (p[:, 1] > m) & (p[:, 0] < size[0] - m) & (p[:, 1] < size[1] - m); e = np.flatnonzero(np.diff(np.r_[0, k.astype(int), 0])); o += [p[a:b] for a, b in zip(e[::2], e[1::2]) if b - a > 3]
    return o
def st(q, w, c): return [dict(p=p, w=w, c=c) for p in q]
def halves(gains, gaze, s0, steps=120, weight=.8, seeds=(1, 1), gap=1.4, a=26., h=.013, reach=5., far=560.):
    o = []
    for side, g, sd in zip((1, -1), gains, seeds):
        H = Half(side, gaze, far, a=a, h=h, reach=reach, hat=1.6, iso=.35, beta=.5); x = H.c.run(H.feed(s0) * weight, gain=H.ok * (g(H) if callable(g) else g), steps=steps, seed=sd); o.append(H.out(x, gap=gap))
    return o
def b01():
    "The same drawing seen by two half brains that meet at the point you look at. The right one hardly adds anything, the left one is over-excited and fills its half with lines that aren't there, small near the centre and large at the edge."
    s0, S = base(); r, l = halves((.97, 1.25), (300., 285.), s0); return st(inside(l, S), .3, BLUE) + st(inside(r, S), .3, RED) + st(s0, .8, INK), S
def aura(H, seed, rough=.55, blob=16., start=(.12, .1)):
    "Arrival time of a wave that starts near the centre of sight and crosses the cortex at uneven speed. 0..1"
    n = nd.gaussian_filter(np.random.default_rng(seed).normal(size=(H.ny, H.nx)), blob); cost = np.exp(rough * n / n.std()); m = MCP_Geometric(np.where(H.ok, cost, 40.)); s = [(int(H.ny * (.5 + start[1])), int(H.pad + H.nx * start[0]))]; T, _ = m.find_costs(s); return T / T[H.ok].max()
def b02(seed=5):
    "aura"
    m0 = hand("marden", 5, 7., (24, 18, 672, 484)); s0 = hand("trail_grazer", 4, 9., (40, 60, 640, 400)); S = (720., 520.); H = Half(1, (215., 250.), 600., a=20., h=.0125, reach=4.6, hat=1.6, iso=.35, beta=.5); T = aura(H, seed); I = H.feed(s0); o = []
    bands = [(.13, .24, RED), (.36, .48, BLUE), (.62, .80, INK)]; blind = np.zeros(H.ok.shape, bool)
    for t0, t1, c in bands:
        g = 1.45 * ease((T - t0) / .02) * ease((t1 - T) / .02); f = (T > t0) & (T < t1); a = H.c.run(0., gain=g * H.ok, steps=170, seed=3, noise=.05); o += st(inside(H.out(a, f, gap=1.3, least=4.), S), .5, c); blind |= (T > t0 - .1) & (T < t1)
    B = nd.gaussian_filter((blind & H.ok).astype(float), .7)
    def seen(p):
        q = H.to(p); v = nd.map_coordinates(B, [q[:, 1] - .5, q[:, 0] - .5], order=1); return (v < .5) | ((p[:, 0] - H.g[0]) < 0)
    return keep([dict(p=res(p, .35), w=3., c=INK) for p in m0] + [dict(p=res(p, .35), w=.5, c=INK) for p in s0], seen) + o, S
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); s, size = globals()[n](); quick(n, s, size); print(n, len(s), ink_time(s), round(time.time() - t), "s", flush=True)
