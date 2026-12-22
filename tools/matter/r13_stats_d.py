"With what the others made: sheets d.."
from r13_stats_lib import *
def _photo(n, step, most, W, H, **k): l, (w, h) = lines_of("r13-photo/" + n); return Seen(l, w, h, step=step, most=most, **k)
def d01_rows_meet_a_stranger():
    "A pen that learned threads on a floor somebody danced over lays them again, but this time a knot by another hand is already lying there."
    W, H = 760, 520; s = _photo("n20-danced-by-one-undone-by-another", 3., 22000, W, H, place=.4, reach=30.); sh = s.sheet(W, H); o = hand("matisse", 5, 5., (250, 120, 260, 260)); s.ink(sh, o)
    return pen(o, RED, .8) + pen(s.go(26000, W, H, sheet=sh, at=s.P[0], seed=1, loyal=1.3), INK, .4), (W, H)
def d02_loom_by_heart():
    "A pen that learned a woven sheet by heart, thread by thread, and weaves it again without a loom."
    W, H = 640, 500; s = _photo("n07-the-loom-without-binding", 2., 24000, W, H, place=.2, reach=26.); return pen(s.go(26000, W, H, at=s.P[0], seed=1, loyal=1.2), INK, .4), (W, H)
def d03_every_moment_once():
    "The knitted sheet taken apart into its moments and made again on empty paper. Every moment must be used, and only once: the longer it goes on, the less what is left fits."
    l, (W, H) = lines_of("fill/fill_silt_gen-s112"); s = Seen(l, W, H, step=1.2, place=0.); o = s.go(len(s.F), 560, 480, at=(280, 240), loyal=1.3, seed=3, once=True)
    b = s.X[:, 2].astype(int); print("moments", len(s.F), "used", len(set(b)), "largest number of uses", np.bincount(b).max(), "distance first/last tenth", s.X[:3000, 3].mean().round(3), s.X[-3000:, 3].mean().round(3))
    k = np.cumsum([len(q) for q in o]) / len(b); return [dict(p=q, w=.4, c=INK if z < .5 else RED) for q, z in zip(o, k)], (560, 480)
def d04_machine_once():
    "The same with a strapped machine, twice as large as its paper was."
    l, (W, H) = lines_of("contraption/run-108"); s = Seen(l, W, H, step=.8, place=0.); o = s.go(len(s.F), W, H, at=(W / 2, H / 2), loyal=1.8, seed=4, once=True); return [dict(p=q * 2, w=.5, c=INK) for q in o], (W * 2, H * 2)
def d05_the_least_alike():
    "A pen that looks for the moment least like this one, and does what was done then."
    l, (W, H) = lines_of("liquid/b-melt"); s = Seen(l, W, H, step=1.2, place=0.); return pen(s.go(9000, 420, 420, at=(210, 210), seed=1, worst=True, top=5), INK, .4), (420, 420)
if __name__ == "__main__": run(globals())
