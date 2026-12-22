"""D: evolutes and caustics: where a line's curvature points."""
from outsider_lib import *
def frame(p):
    v = np.gradient(p, axis=0); a = np.gradient(v, axis=0); sp = np.hypot(*v.T)
    kap = (v[:, 0] * a[:, 1] - v[:, 1] * a[:, 0]) / sp ** 3
    tn = v / sp[:, None]; nrm = np.c_[-tn[:, 1], tn[:, 0]]
    return tn, nrm, kap
def evolute(p, lim):
    tn, nrm, kap = frame(p); r = 1 / np.where(np.abs(kap) < 1e-9, 1e-9, kap)
    return split(p + nrm * r[:, None], np.abs(r) > lim)
def caustic(p, alpha, lim):
    tn, nrm, kap = frame(p); u = np.array([np.cos(alpha), np.sin(alpha)])
    refl = u - 2 * (nrm @ u)[:, None] * nrm; sinphi = np.abs(nrm @ u)
    l = sinphi / (2 * np.where(np.abs(kap) < 1e-9, 1e-9, kap)); l = -l * np.sign(nrm @ u)
    return split(p + refl * l[:, None], np.abs(l) > lim)
def sv(name, st, seed, **par): save(T, name, st, S, seed, par, pen=.3)
rng = np.random.default_rng(2)
z = blob(rng, 4000, 9, .6); b = np.c_[z.real, z.imag] * 50 + [150, 109]; b = np.r_[b, b[:1]]
src = smooth(resample(r1("wild/a05-reads-itself", 0), n=12000), 25)
sv("d02-recorded-line-evolute", clipbox([{"p": src, "w": .2}] + evolute(src, 300)), 5)
sv("d03-evolute-alone", clipbox(evolute(src, 300)), 5)
e2 = []
for e in evolute(src, 120):
    if len(e) > 30: e2 += evolute(smooth(e, 4), 200)
sv("d04-evolute-of-evolute", clipbox(e2), 5)
sv("d05-caustic-of-recorded-line", clipbox([{"p": src, "w": .2}] + caustic(src, .9, 200)), 5)
st = []
for al in np.linspace(0, np.pi, 7)[:-1]: st += caustic(src, al, 150)
sv("d06-six-suns", clipbox(st), 5)
