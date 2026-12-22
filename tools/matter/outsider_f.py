"""F: shutter pushed: long things that speed up, machines, debris, raster."""
from outsider_shutter import *
def sv(name, st, seed=0, **par): save(T, name, st, S, seed, par, pen=.3)
TAU = 2 * np.pi

def truss(L=270, a=30, n=18):
    xs = np.linspace(-L / 2, L / 2, n + 1); pts = []; ch = []
    for x in xs:
        pts += [[x, -a / 2, -a / 2], [x, a / 2, -a / 2], [x, a / 2, a / 2], [x, -a / 2, a / 2]]
    for j in range(4): ch.append([i * 4 + j for i in range(n + 1)])
    for i in range(n + 1): ch.append([i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 3, i * 4])
    for j in range(4): ch.append([i * 4 + (j + i % 2) % 4 if False else i * 4 + (j + (i % 2)) % 4 for i in range(n + 1)])
    return np.array(pts, float), ch

def expo(k): return lambda t: TAU * k * t ** 3

tr = truss()
sv("f01-truss-spins-up-on-its-own-axis", expose([Body(*tr, axis=(1, 0, 0), theta=expo(5), at=(150, 109, 0))], slit(), cam(0, 0)))
sv("f02-truss-spins-up-like-a-propeller", expose([Body(*tr, axis=(0, 0, 1), theta=expo(3), at=(150, 109, 0))], slit(), cam(0, .5)))
sv("f03-truss-tumbles", expose([Body(*tr, axis=(.3, 1, .4), theta=expo(4), at=(150, 109, 0))], slit(), cam(.2, .4)))
p = resample(r1("wild/a05-reads-itself", 0), n=2500); p = (p - (p.min(0) + p.max(0)) / 2) * .95
sv("f04-recorded-line-spins-up-about-its-length", expose([Body(*poly(p), axis=(1, 0, 0), theta=expo(4), at=(150, 109, 0))], slit(), cam(0, .25)), 5)
sv("f05-recorded-line-radar", expose([Body(*poly(p * .9), axis=(0, 0, 1), turns=.8, at=(150, 109, 0))], radar(150, 109, a0=np.pi), wrap=True), 5)

def machine(rng, at=(150, 109, 0), sc=1.):
    """a base, arms on arms, wheels and a box at the ends; each part turns on its parent"""
    bodies = []
    base = Body(*box(120 * sc, 14 * sc, 50 * sc), axis=(0, 1, 0), turns=rng.uniform(-.6, .6), at=at); bodies.append(base)
    par = base; pos = np.array([rng.uniform(-40, 40) * sc, -7 * sc, 0])
    for i in range(rng.integers(3, 6)):
        L = rng.uniform(30, 70) * sc; kind = rng.integers(3)
        ax = [(0, 0, 1), (1, 0, 0), (0, 1, 0)][rng.integers(3)]
        if kind == 0: part = join(shift(box(L, 6 * sc, 6 * sc), (L / 2, 0, 0)), shift(wheel(9 * sc, 4, 24), (L, 0, 0)))
        elif kind == 1: part = join(wheel(L / 2, int(rng.integers(3, 9)), 48), poly([[0, 0], [L, 0]]))
        else: part = join(shift(box(L, L * .4, L * .3), (L / 2, 0, 0)), poly([[0, 0], [L, 0]]))
        b = Body(*part, axis=ax, turns=rng.uniform(-4, 4), phase=rng.random(), at=pos, parent=par); bodies.append(b)
        if rng.random() < .7: par = b; pos = np.array([L, 0, 0])
        else: pos = np.array([rng.uniform(-50, 50) * sc, -7 * sc, rng.uniform(-20, 20) * sc])
    return bodies

for s in (1, 2):
    m = machine(np.random.default_rng(s))
    sv(f"f06-machine-{s}-still", still(m, .5, cam(.4, .3)), s)
    sv(f"f06-machine-{s}-slit", expose(m, slit(), cam(.4, .3)), s)
    sv(f"f06-machine-{s}-radar", expose(m, radar(150, 109), cam(.4, .3), wrap=True), s)

# f07 debris: many small tumbling things, slit
rng = np.random.default_rng(7); bs = []
for i in range(36):
    k = rng.integers(3); s_ = rng.uniform(8, 26)
    part = [box(s_, s_ * rng.uniform(.3, 1.5), s_ * rng.uniform(.3, 1.5)), wheel(s_ * .7, int(rng.integers(2, 7)), 32), join(box(s_ * 1.6, 3, 3), shift(wheel(s_ * .4, 3, 24), (s_ * .8, 0, 0)))][k]
    bs.append(Body(*part, axis=rng.normal(size=3), turns=rng.uniform(-1, 1) * 30 * rng.random() ** 2, phase=rng.random(), at=(rng.uniform(20, 280), rng.uniform(20, 198), 0)))
sv("f07-debris", expose(bs, slit(), cam(.3, .3)), 7)

# f08 raster: the exposure goes row by row like a pen filling a page; one tumbling frame
def raster(bodies, rows, C, W=300., H=218.):
    out = []
    for k in range(rows):
        y0, y1 = k * H / rows, (k + 1) * H / rows
        phi = (lambda k: lambda x, y: (k + x / W) / rows)(k)
        st = expose(bodies, phi, C, nt=1500, t0=k / rows, t1=(k + 1) / rows, box=(3, max(3, y0), 297, min(215, y1)))
        out += st
    return out
sv("f08-raster-frame-12rows", raster([Body(*box(150, 110, 90), axis=(.2, 1, .3), turns=.9, at=(150, 109, 0))], 12, cam(.4, .3)))
sv("f08-raster-wheel-30rows", raster([Body(*wheel(95, 10), axis=(0, 0, 1), turns=.35, at=(150, 109, 0))], 30, cam()))
