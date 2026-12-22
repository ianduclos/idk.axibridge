"""r13 photo, 9: undoing."""
from r13_photo_lib import *
from r13_photo_6 import film, floor_path, rake
def ruled(W, H, gap, m=10., step=1.2): x = np.linspace(m, W - m, 600); return [np.c_[x, np.full(600, y)] for y in np.arange(m, H - m + .1, gap)]
def n20_danced_by_one_undone_by_another():
    "Threads on a floor. One performer dances the score through them; then another performer's film of the same score is run backwards to put everything right. Had they danced alike, the sheet would be ruled paper."
    W, H = 760., 520.; a, b = (floor_path(film(k)[2], W, H) for k in "ab"); q, L = rake(ruled(W, H, 5.), a, r=14., grip=.6, step=1.); q, M = rake(q, b, r=14., grip=.6, step=1., undo=True); print(round(L / 1000, 1), round(M / 1000, 1), "m"); return full(ink(q, .4, INK), (W, H), 2.), (W, H)
def n29_undone_in_the_wrong_order():
    "The first half of one film, cut into five chapters. All five are danced into a net of threads, then all five are taken back exactly, but first chapter first. Wherever only one chapter ever went, the net is as it was. What is left is only where the order mattered."
    W, H = 760., 520.; a = floor_path(film("a")[2], W, H); a = a[:int(len(a) * .55)]; e = np.linspace(0, len(a) - 1, 6).astype(int); part = [a[i:j + 1] for i, j in zip(e, e[1:])]; o = []
    for q, c in ((ruled(W, H, 8.), INK), ([p[:, ::-1] for p in ruled(H, W, 8.)], BLUE)):
        for undo in (False, True):
            for p in part:
                q, _ = rake(q, p, r=15., grip=.6, step=.5, undo=undo); n = sum(map(len, q)); print(n, "points", flush=True)
                if n > 400000: raise RuntimeError("threads stretch without end")
        o += ink(q, .45, c)
    return full(o, (W, H), 2.4), (W, H)
if __name__ == "__main__":
    if "check" in sys.argv:
        W, H = 760., 520.; a = floor_path(film("a")[2], W, H)
        for f in (.1, .3, 1.):
            p = a[:int(len(a) * f)]; q0 = ruled(W, H, 5.); q, L = rake(q0, p, r=14., grip=.6, step=.6); far = max(np.abs(z[:, 1] - z0[0, 1]).max() for z, z0 in zip(q, q0)); q, _ = rake(q, p, r=14., grip=.6, step=.6, undo=True); d = np.concatenate([np.abs(z[:, 1] - z0[0, 1]) for z, z0 in zip(q, q0)]); print(f"first {f:.0%} of the film: threads carried up to {far:.0f} mm; after running it backwards median {np.median(d):.3f}, 95% {np.percentile(d, 95):.2f}, worst {d.max():.1f} mm off", flush=True)
    run(globals())
