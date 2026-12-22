"""H: bumpy time. The sheet is not exposed by a clean sweep: the moment of each point is a lumpy field.
Where the field has a hill or a hollow, a turning lattice closes into rings."""
from outsider_shutter import *
from outsider_g import mast, plan
from scipy.ndimage import distance_transform_edt
def sv(name, st, seed=0, **par): save(T, name, st, S, seed, par, pen=.28); return st

def noise(seed, n=6, freq=.035):
    r = np.random.default_rng(seed); k = r.normal(size=(n, 2)) * freq; ph = r.random(n) * TAU; a = r.normal(size=n); a /= np.abs(a).sum()
    return lambda x, y: sum(a[i] * np.sin(k[i, 0] * x + k[i, 1] * y + ph[i]) for i in range(n))
def lumpy(seed, amp=.2, freq=.035, n=6, grow=None):
    nz = noise(seed, n, freq)
    if grow: return lambda x, y: x / 300. + amp * np.clip((x - grow[0]) / (grow[1] - grow[0]), 0, 1) ** 1.5 * nz(x, y)
    return lambda x, y: x / 300. + amp * nz(x, y)
def ex(bodies, phi, C=None, nt=5000): return expose(bodies, phi, C, nt=nt, t0=-.35, t1=1.35)

if __name__ == "__main__":
    rng = np.random.default_rng(11); m1 = mast(rng); pl = plan(rng); tr = truss(); AT = (150, 109, 0); C = cam(.2, .4)
    sv("h01-mast-time-gets-lumpier", ex([Body(*m1, axis=(.15, .3, 1), turns=.9, at=AT)], lumpy(3, .5, grow=(20, 300)), C), 3)
    sv("h02-truss-slow-lumpy", ex([Body(*tr, axis=(0, .2, 1), turns=.45, at=AT)], lumpy(5, .45), C), 5)
    sv("h03-plan-lumpy-spin-up", ex([Body(*pl, axis=(0, 0, 1), theta=lambda t: TAU * 1.2 * t * abs(t), at=AT)], lumpy(4, .5)), 4)
    r7 = np.random.default_rng(7); bs = []
    for i in range(30):
        k = r7.integers(3); s_ = r7.uniform(10, 30)
        part = [box(s_, s_ * r7.uniform(.3, 1.5), s_ * r7.uniform(.3, 1.5)), wheel(s_ * .7, int(r7.integers(2, 7)), 32), join(box(s_ * 1.6, 3, 3), shift(wheel(s_ * .4, 3, 24), (s_ * .8, 0, 0)))][k]
        bs.append(Body(*part, axis=r7.normal(size=3), turns=r7.uniform(-3, 3), phase=r7.random(), at=(r7.uniform(20, 280), r7.uniform(20, 198), 0)))
    sv("h04-tray-of-parts-lumpy", ex(bs, lumpy(8, .5, freq=.05), cam(.3, .3)), 7)
    # h05 exposure spreads outward from a recorded line
    p = resample(r1("wild/a05-reads-itself", 0), n=6000); g = np.ones((218 * 2, 300 * 2), bool)
    ij = np.clip((p * 2).astype(int), 0, [599, 435]); g[ij[:, 1], ij[:, 0]] = False; D = distance_transform_edt(g) / 2; D = D / D.max()
    def from_line(x, y): return map_coordinates(D, [np.clip(y * 2, 0, 435), np.clip(x * 2, 0, 599)], order=1)
    sv("h05-truss-exposed-outward-from-a-recorded-line", expose([Body(*tr, axis=(0, .2, 1), turns=.6, at=AT)], from_line, C, nt=5000), 5)
    sv("h05b-the-recorded-line-and-the-truss", [{"p": p, "w": .2}] + expose([Body(*truss(270, 60, 14), axis=(0, 0, 1), turns=.4, at=AT)], from_line, cam(), nt=5000), 5)
    # h06 one small box flying a loop many times through lumpy time
    fly = lambda t: np.c_[110 * np.cos(TAU * 5 * t), 70 * np.sin(TAU * 7 * t), 0 * t]
    sv("h06-one-box-many-times", ex([Body(*box(26, 18, 22), axis=(.3, 1, .5), turns=11, at=AT, move=fly)], lumpy(9, .5), C, nt=9000), 9)
    # h07 fine lumps: cells
    sv("h07-mast-fine-lumps", ex([Body(*m1, axis=(.15, .3, 1), turns=.7, at=AT)], lumpy(12, .35, freq=.09, n=9), C), 12)
    # h08 one big cube, bare
    sv("h08-cube-lumpy", ex([Body(*box(120, 120, 120), axis=(.4, 1, .2), turns=1.1, at=AT)], lumpy(13, .6), cam(.5, .4)), 13)
    sv("h09-truss-rocking-lumpy", ex([Body(*tr, axis=(0, .2, 1), theta=lambda t: .9 * np.sin(TAU * 2.5 * t), at=AT)], lumpy(14, .5), C), 14)
