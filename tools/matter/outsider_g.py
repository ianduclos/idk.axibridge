"""G: long built things turning in front of the slit; plus misuse (noise exposure, generations)."""
from outsider_shutter import *

def sv(name, st, seed=0, **par): save(T, name, st, S, seed, par, pen=.28); return st

def mast(rng, L=260, n=22, a0=34, a1=8):
    """tapered lattice with cross-arms, rings and a hanging line: an aerial, a jib"""
    xs = np.linspace(-L / 2, L / 2, n + 1); pts = []; ch = []
    for i, x in enumerate(xs):
        a = a0 + (a1 - a0) * i / n
        pts += [[x, -a / 2, -a / 2], [x, a / 2, -a / 2], [x, a / 2, a / 2], [x, -a / 2, a / 2]]
    for j in range(4): ch.append([i * 4 + j for i in range(n + 1)])
    for i in range(n + 1): ch.append([i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 3, i * 4])
    for j in range(4): ch.append([i * 4 + (j + (i % 2)) % 4 for i in range(n + 1)])
    part = (np.array(pts, float), ch); parts = [part]
    for _ in range(rng.integers(2, 5)):
        x = rng.uniform(-L / 2, L / 2); k = rng.integers(3)
        if k == 0: parts.append(shift(wheel(rng.uniform(8, 26), int(rng.integers(0, 6)), 40), (x, 0, 0)))
        elif k == 1:
            h = rng.uniform(20, 60); parts.append(shift(poly([[0, -h], [0, h], [6, h], [6, -h], [0, -h]]), (x, 0, 0)))
        else:
            w = wheel(rng.uniform(10, 22), 0, 40); w = (w[0][:, [2, 0, 1]], w[1]); parts.append(shift(w, (x, 0, 0)))
    return join(*parts)

def plan(rng, W=240, H=70, depth=5):
    """a rectilinear plan: rooms by splitting"""
    rects = [(-W / 2, -H / 2, W / 2, H / 2)]
    for _ in range(depth):
        new = []
        for (x0, y0, x1, y1) in rects:
            if rng.random() < .25 or min(x1 - x0, y1 - y0) < 12: new.append((x0, y0, x1, y1)); continue
            if (x1 - x0) > (y1 - y0) * rng.uniform(.6, 1.6):
                m = rng.uniform(x0 + (x1 - x0) * .3, x0 + (x1 - x0) * .7); new += [(x0, y0, m, y1), (m, y0, x1, y1)]
            else:
                m = rng.uniform(y0 + (y1 - y0) * .3, y0 + (y1 - y0) * .7); new += [(x0, y0, x1, m), (x0, m, x1, y1)]
        rects = new
    parts = []
    for (x0, y0, x1, y1) in rects:
        d = 1.2; r = np.array([[x0 + d, y0 + d], [x1 - d, y0 + d], [x1 - d, y1 - d], [x0 + d, y1 - d], [x0 + d, y0 + d]])
        parts.append(poly(resample(r, n=24)))
    return join(*parts)

if __name__ == "__main__":
    rng = np.random.default_rng(11); tr = truss(); C = cam(.2, .4); AT = (150, 109, 0)
    sv("g01-truss-rocks", expose([Body(*tr, axis=(0, 0, 1), theta=lambda t: 1.2 * np.sin(TAU * 7 * t), at=AT)], slit(), cam(0, .5)))
    sv("g02-truss-slows-to-a-stop", expose([Body(*tr, axis=(.2, .3, 1), theta=lambda t: TAU * 3 * (1 - t) ** 3, at=AT)], slit(), C))
    sv("g03-two-trusses-counter", expose([Body(*tr, axis=(0, 0, 1), theta=expo(2.5), at=AT), Body(*truss(250, 22, 14), axis=(0, .3, 1), theta=lambda t: -TAU * 2 * t ** 2 + 1, at=AT)], slit(), C))
    m1 = mast(rng)
    sv("g04-mast-still", still([Body(*m1, at=AT)], 0, C), 11)
    g4 = sv("g04-mast-spins-up", expose([Body(*m1, axis=(.15, .3, 1), theta=expo(3.5), at=AT)], slit(), C), 11)
    p = resample(r1("wild/a05-reads-itself", 0), n=2500); p = (p - (p.min(0) + p.max(0)) / 2) * .9
    sv("g05-recorded-line-as-propeller", expose([Body(*poly(p), axis=(0, 0, 1), theta=expo(2.2), at=AT)], slit()), 5)
    pl = plan(rng)
    sv("g06-plan-still", still([Body(*pl, at=AT)], 0), 11)
    sv("g06-plan-spins-up", expose([Body(*pl, axis=(0, 0, 1), theta=expo(2.6), at=AT)], slit()), 11)
    sv("g07-mast-slit-from-the-top", expose([Body(*m1, axis=(.15, .3, 1), theta=expo(2.5), at=AT)], lambda x, y: y / 218., C), 11)
    # g08 exposure that wanders: time is a bumpy field, not a clean sweep
    def bumpy(seed, amp=.18):
        r = np.random.default_rng(seed); k = r.normal(size=(6, 2)) * .035; ph = r.random(6) * TAU; a = r.normal(size=6)
        return lambda x, y: np.clip(x / 300. * (1 - 2 * amp) + amp + amp / 3 * sum(a[i] * np.sin(k[i, 0] * x + k[i, 1] * y + ph[i]) for i in range(6)), 0, 1)
    sv("g08-mast-bumpy-time", expose([Body(*m1, axis=(.15, .3, 1), theta=expo(2.5), at=AT)], bumpy(3), C), 3)
    sv("g08-plan-bumpy-time", expose([Body(*pl, axis=(0, 0, 1), turns=.5, at=AT)], bumpy(4, .25)), 4)
    # g09 generations: the picture becomes the object and is exposed again
    st = [s for s in g4]
    for gen in range(1, 4):
        pts = np.vstack([np.c_[s - [150, 109], np.zeros(len(s))] for s in st]); ch = []; k = 0
        for s in st: ch.append(list(range(k, k + len(s)))); k += len(s)
        st = expose([Body(pts, ch, axis=(0, 0, 1), turns=.35, at=AT)], slit(), nt=1500)
        st = [resample(s, n=max(2, min(len(s), 60))) for s in st]
        sv(f"g09-mast-generation-{gen + 1}", st, 11)
