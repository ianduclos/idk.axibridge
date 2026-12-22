from solids_sewn import *
S = (300, 218); H = .02
def zipself(c, k, a, L):   # edge of piece k: points a+1.. sewn to a-1..
    e = c.edge[k]; n = len(e); I = [e[(a + q) % n] for q in range(L)]; J = [e[(a - q) % n] for q in range(L)]; c.sew(I, J)
def fit(c, R, sp, size=S, fill=.78): return min(size[0] / sp[0], size[1] / sp[1]) * fill
def o01(r):   # two different outlines of the same length, sewn all round
    A = scaled(rough(r, 5)); B = scaled(rough(r, 4)); B = B * Polygon(A).length / Polygon(B).length; c = Cloth([A, B], H, r); a, b = c.edge; n = min(len(a), len(b)); sh = int(r.integers(n))
    c.sew(a[:n], b[::-1][(np.arange(n) + sh) % n]); c.close().chords().guess(r).settle(4000, bend=.5, seam=0, breath=.03); return c
def o02(r):   # one outline zipped to itself from three corners, the rest open
    A = scaled(rough(r, 7)); c = Cloth([A], H, r); n = len(c.edge[0]); at = np.sort(r.choice(6, 3, replace=False)) * n // 6
    for a in at: zipself(c, 0, int(a), int(n * r.uniform(.05, .08)))
    c.close().chords().guess(r).settle(4000, bend=.5, seam=0, breath=.01); return c
def o03(r):   # crossing: arc A to arc C, B to D. a handle
    A = scaled(strips(r, 4)); c = Cloth([A], H, r); e = c.edge[0]; n = len(e); q = n // 9; at = [0, 2 * q, 4 * q, 6 * q]
    c.sew(e[at[0]:at[0] + q], e[at[2]:at[2] + q][::-1]); c.sew(e[at[1]:at[1] + q], e[at[3]:at[3] + q][::-1]); c.close().chords().guess(r).settle(5000, bend=.5, seam=0, breath=.01); return c
def o04(r):   # a plan of bars, corners sewn up like a carton with the wrong flaps
    A = scaled(strips(r, 5)); c = Cloth([A], H, r); n = len(c.edge[0]); a = 0
    while a < n - 20: L = int(r.integers(8, 26) * .03 / H); zipself(c, 0, a + L, L); a += 2 * L + int(r.choice([0, 5, 21]))
    c.close().chords().guess(r).settle(5000, bend=.5, seam=0, breath=.02); return c
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); f, sd = nm.split("-"); r = np.random.default_rng(int(sd))
        try:
            c = globals()[f](r); R, sp = look(c, r); b = Body(c, R, fit(c, R, sp)); o = show(b, S, hidden=.16); save("solids", "o-" + nm[1:] + "b", o, S, int(sd), {"probe": f}); print(nm, c.nv, len(o), c.strain(), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
