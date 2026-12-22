"""A: a closed line is a map of the disc (harmonic extension of its Fourier series). Feed it itself."""
from outsider_lib import *

def coefs(z, K):
    c = np.fft.fft(z) / len(z); return c, K

def F(cK, w):
    c, K = cK; out = np.zeros_like(w) + c[0]
    for k in range(1, K + 1):
        out = out + c[k] * w ** k + c[-k] * np.conj(w) ** k
    return out

def norm(z, r=1.):
    z = z - z.mean(); return z / np.abs(z).max() * r

def cz(z): return np.c_[z.real, z.imag]
def close(z): return np.r_[z, z[:1]]

def key(n=2048):
    """a rectilinear thing"""
    P = np.array([[0,0],[6,0],[6,1],[3.2,1],[3.2,2],[4,2],[4,3],[3.2,3],[3.2,5],[5,5],[5,8],[1,8],[1,5],[2.2,5],[2.2,1],[0,1]], float)
    P = np.r_[P, P[:1]]; p = resample(P, n=n + 1)[:-1]
    return p[:, 0] + 1j * p[:, 1]

def go(name, z, K, r, iters, seed, clip=3.):
    z = norm(z, r); cK = coefs(z, K); zs = [z]; 
    for i in range(iters):
        w = F(cK, zs[-1]); zs.append(w)
    st = []
    for i, w in enumerate(zs):
        p = cz(close(w)); bad = np.abs(close(w)) > clip
        st += [{"p": q, "w": .5 if i == 0 else .3} for q in split(p, bad)]
    save(T, name, fit(st), S, seed, {"K": K, "r": r, "iters": iters}, pen=.3)

rng = np.random.default_rng(1)
b = blob(rng)
go("a01-blob-through-itself", b, 12, 1.0, 6, 1)
go("a02-blob-straddles", b, 10, 1.25, 4, 1)
go("a03-key-through-itself", key(), 40, 1.0, 5, 0)
go("a04-key-straddles", key(), 24, 1.12, 3, 0)
# a05: the curve at many sizes, read by itself
z = norm(key()); cK = coefs(z, 30)
st = [{"p": cz(close(F(cK, z * r))), "w": .3} for r in np.linspace(.15, 1.06, 14)]
save(T, "a05-key-sizes", fit(st), S, 0, {"K": 30}, pen=.3)
# a06: two things read each other
zb = norm(blob(np.random.default_rng(4), rough=.8)); cb = coefs(zb, 14)
st = [{"p": cz(close(z)), "w": .25}, {"p": cz(close(zb)) + [2.4, 0], "w": .25},
      {"p": cz(close(F(cb, z * .97))) + [4.8, 0]}, {"p": cz(close(F(cK, zb * .97))) + [7.2, 0]},
      {"p": cz(close(F(cb, F(cK, zb * .97) * .97))) + [9.6, 0]}]
save(T, "a06-two-read-each-other", fit(st), S, 4, {}, pen=.35)
# a07: the recorded a05 line (open) closed by going back on itself, through itself
p = resample(r1("wild/a05-reads-itself", 0), n=2048); p = np.r_[p, p[::-1]][::2]
za = p[:, 0] + 1j * p[:, 1]
go("a07-recorded-line-through-itself", za, 60, 1.0, 3, 5)
go("a08-recorded-line-straddles", za, 40, 1.08, 2, 5, clip=2.2)
