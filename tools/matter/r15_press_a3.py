"""Probe a, question 3: the same wrong cut, but in the loose rows, and the tight part of the body refuses: it keeps its shape and may only be moved.
ease: the weights fall towards the old outline (down to `ease`), so that the rows there spread instead of crowding into a cord."""
from r15_press_a2 import *
def refuse(at=(100, 230), n=(90, 90), corners=(0, .29, .5, .79), reach=45, scale=.9, turn=0, name="a02-one-line", w=.3, free=False, h0=.6, h=2.5, ease=1., over=25., put=None, soften=False, keep=0):
    L = body(name) if isinstance(name, str) else name; cut = strand(L, A(at), *n); M = Mesh(rim(L), h, cut=cut, h0=h0); P = frame(M, idx=M.lips, corners=corners); d = cKDTree(cut).query(M.V)[0]; e = cKDTree(M.V[M.rim]).query(M.mid)[0]; k = ease ** (1 - np.clip(e / over, 0, 1)); S = np.flatnonzero(d > reach)
    if soften: k = k * (1 + 15 * np.clip((cKDTree(cut).query(M.mid)[0] - (reach - 18)) / 18, 0, 1) ** 2)           # stiffer little by little before the part that refuses
    if put: t = np.radians(turn); q = (M.V[S] - M.V[S].mean(0)) @ A([[np.cos(t), np.sin(t)], [-np.sin(t), np.cos(t)]]) * scale + A(put); P.update({int(i): tuple(x) for i, x in zip(S, q)})
    M.lay(P, k, stiff=[(S, scale, turn)] if reach and not put else (), free=free)
    if keep:                                                    # contact: the old outline may come no nearer to the edge than `keep` mm
        R = np.setdiff1d(M.rim, S); lo, hi = A([8.6 + keep] * 2), A([594 - 8.6 - keep, 420 - 8.6 - keep])
        for _ in range(3): u = M.U[R]; v = np.clip(u, lo, hi); out = np.abs(u - v).max(1) > .01; P.update({int(i): tuple(x) for i, x in zip(R[out], v[out])}); M.lay(P, k, stiff=[(S, scale, turn)] if reach and not put else (), free=free)
    return M, L
JOBS = dict(u1=dict(put=(312, 218), scale=.9, keep=32, reach=60, ease=.4, h=1.5, h0=.45), u3=dict(name="a01-two-ringers-again", at=(85, 220), n=(70, 90), put=(320, 215), scale=.9, reach=56, keep=32, ease=.4, h=1.5, h0=.45))
KEEP = dict(u1="a02-the-body-refuses", u3="a03-the-body-refuses-in-colour"); KEEP_WHY = dict(u1="The sheet's edge is a slit cut into the loose rows of the body; the loose rows are pulled out to a frame, the body itself keeps its shape and hangs in the hole.", u3="The same wrong cut in the three-pen body: its loose rows line the sheet, its tight part lies on top of them unchanged.")
LOOK = dict(u1=((150, 270, 100, 70),), u3=((120, 270, 100, 70),))
if __name__ == "__main__":
    for t in sys.argv[1:]:
        M, L = refuse(**JOBS[t]); S = M.draw(L, .3, soft=1.4); look("a3-" + t, S, T); [look(f"a3-c{i}{t}", S, T, box=b) for i, b in enumerate(LOOK[t])]
        if t in KEEP: save(KEEP[t], S, KEEP_WHY[t], T)
