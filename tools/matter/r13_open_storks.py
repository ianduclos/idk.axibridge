from r13_open_lib import *
def flock(t0="2015-06-24", t1="2015-07-28", every=600):
    d = storks(); g = np.arange(np.datetime64(t0).astype("datetime64[s]").astype(int), np.datetime64(t1).astype("datetime64[s]").astype(int), every); n = [k for k, v in d.items() if v[-1, 0] >= g[-1]]
    q = np.stack([np.c_[np.interp(g, d[k][:, 0], d[k][:, 1]) * 88.6, np.interp(g, d[k][:, 0], d[k][:, 2]) * -111.2] for k in n], 1); return g, n, q - q.reshape(-1, 2).mean(0)
if __name__ == "__main__":
    g, n, q = flock(); q = q + np.random.default_rng(0).normal(0, 1e-5, q.shape); print(len(n), q.shape); P = Pegs(q[0], frame(q)); [P.loop({i}) if 0 else None for i in range(1)]
    a, b = next(e for e in P.edges() if max(e) < P.n); P.loop({a, b}); last = 0
    for i, z in enumerate(q[1:]):
        P.move(z); v = P.total()
        if i % 144 == 143: print(str(np.datetime64(int(g[i]), "s"))[5:10], v if v < 1e9 else f"{float(v):.1e}", P.flips, np.round(np.ptp(z, axis=0), 1), flush=True)
