"""Probe a, question 4: negative weights. Ruled rows over the whole sheet, the rim pinned where it already is, so nothing should move. In one patch neighbours push instead of pull, and the paper folds over itself.
A pinned flat sheet stays flat whatever the weights (a straight ramp satisfies any constant weights but not a jump); the reason to move is the border of the patch."""
from r15_press_flat import *
def ruled(pitch=3., col=INK, m=8.6): return [(even_steps(A([[m, y], [594 - m, y]]), .5), col) for y in np.arange(m, 420 - m + .01, pitch)]
def fold(patches, pitch=3., w=.5, h=2.2, L=None, inside=None, soft=1.2, rel=0.):
    "patches: [(polygon, weight)]"
    b = A([[8.6, 8.6], [585.4, 8.6], [585.4, 411.4], [8.6, 411.4]]); M = Mesh(b, h, seams=[q for q, _ in patches]); k = np.ones(len(M.F))
    for q, x in patches: k[shapely.contains_xy(shapely.Polygon(q), M.mid)] = x
    M.lay({int(i): tuple(M.V[i]) for i in M.rim}, k); L = L or ruled(pitch)
    if inside:                                                  # the stretch of a row that lies in a patch gets a pen of its own
        N = []; G = [shapely.Polygon(q) for q, _ in patches]
        for p, c in L:
            z = np.zeros(len(p), int)
            for i, g in enumerate(G): z[shapely.contains_xy(g, p)] = i + 1
            b = np.flatnonzero(np.diff(z)) + 1; e = np.r_[0, b, len(p)]; N += [(p[max(0, i - 1):j], c if not z[i] else inside[z[i] - 1]) for i, j in zip(e[:-1], e[1:]) if j - max(0, i - 1) > 3]
        L = N
    M.inside = (-900., 1500.); return crop(M.draw(L, w, soft=soft, most=1e9, rel=rel), (8.1, 8.1, 577.8, 403.8)), M
def blob(x, y, r, n, seed, squash=.7, turn=0):
    "A many-sided patch with soft corners."
    g = np.random.default_rng(seed); a = np.sort(np.linspace(0, 2 * np.pi, n, False) + g.uniform(-.3, .3, n)); q = np.c_[np.cos(a), squash * np.sin(a)] * (r * g.uniform(.75, 1.15, n))[:, None]; t = np.radians(turn); q = q @ A([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]) + [x, y]; q = even_steps(np.vstack([q, q[:1]]), 1)[:-1]; return nd.gaussian_filter1d(q, 5, axis=0, mode="wrap")
JOBS = dict(s0=dict(patches=[(blob(330, 230, 75, 4, 2), -2.)]), s1=dict(patches=[(blob(330, 230, 75, 4, 2), -.5)]), s2=dict(patches=[(blob(330, 230, 60, 3, 5, 1.), -.8)]), s3=dict(patches=[(blob(210, 150, 55, 4, 2, .8), -2.), (blob(400, 270, 70, 4, 3, .6), -.55)]))
JOBS.update(t0=dict(JOBS["s0"], inside=(RED,), pitch=2.4, w=.4, h=1., rel=.9), t1=dict(JOBS["s0"], pitch=2.4, w=.4, h=1.6), t3=dict(JOBS["s3"], inside=(RED, BLUE), pitch=2.7, h=1., rel=.9, w=.4), t4=dict(patches=[([(210, 110), (400, 90), (430, 250), (190, 280)], -2.)], inside=(RED,), pitch=3, w=.5, h=1.6))
if __name__ == "__main__":
    for t in sys.argv[1:]: look("a4-" + t, fold(**JOBS[t])[0], T)
