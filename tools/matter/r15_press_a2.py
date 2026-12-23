"""Probe a, question 2: the cut in a wrong place. A slit along the line itself, through the tightest part of the body, becomes the edge of the sheet; the outline becomes a hole inside it."""
from r15_press_flat import *
def strand(L, at, before, after, i=None):
    "The stretch of line that passes nearest to a point, from `before` mm in front of it to `after` mm behind."
    k, p = min(((np.hypot(*(p - at).T).min(), j) for j, (p, _) in enumerate(L)))[1], None; p = L[k][0]; j = int(np.argmin(np.hypot(*(p - at).T))); st = np.hypot(*(p[1] - p[0])); n = np.arange(j - int(before / st), j + int(after / st)) % (len(p) - 1); q = p[n]; return nd.gaussian_filter1d(q, 3 / st, axis=0, mode='nearest')
def inside_out(L, cut, corners=(0, .29, .5, .79), hole=None, h0=.6):
    M = Mesh(rim(L), 2.5, cut=cut, h0=h0); P = frame(M, idx=M.lips, corners=corners); M.lay(P)
    if hole:                                                    # the outline keeps its shape, mirrored (it is now seen from inside), at the size and turn asked for
        q = M.V[M.rim]; z = (q - q.mean(0)) @ [1, 1j]; u = M.U[M.rim] @ [1, 1j]; u -= u.mean(); a = np.angle((u * z).sum()) + np.radians(hole[3]); v = np.conj(z) * np.exp(1j * a) * hole[2]; P.update({int(i): (hole[0] + x.real, hole[1] + x.imag) for i, x in zip(M.rim, v)}); M.lay(P)
    return M
JOBS = dict(p=dict(hole=(330, 215, .35, 0)), q=dict(hole=(250, 230, .5, 0)), r=dict(at=(470, 260), hole=(300, 205, .42, 0)))
def make(tag, at=(285, 215), hole=None, n=(80, 110), corners=(0, .29, .5, .79)): L = body("a02-one-line"); cut = strand(L, A(at), *n); print(cut[[0, -1]]); return inside_out(L, cut, corners, hole).draw(L, .3)
if __name__ == "__main__":
    for t in sys.argv[1:]: look("a2-" + t, make(t, **JOBS[t]), T)
