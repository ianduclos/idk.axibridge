from volume_e import *
def crowd(seed, size=Z, n=3400, dims=(60, 45, 12), pts=9, room=(110, 85, 90), v=(120, 80, 30), w=None, g=0, pw=2.2, a=(60, 45, 12), b=(-45, 25, 12), ay=.3, ax=.3, m=12, damp=1, mu=.1, q=None):
    """a slab adrift in a closed room; a row of points on it, crowded towards one corner"""
    r = np.random.default_rng(seed); cor = box8(*dims); a, b = np.array(a, float), np.array(b, float)
    O = toss(r, cor, ROOM(0, 0, *room), (0, 0, 0), v, n, g=g, w=r.normal(0, 1.6, 3) if w is None else w, damp=damp, mu=mu, q=q); P = [a+(b-a)*u**pw for u in np.linspace(0, 1, pts)]
    C = [cam(way(O, p), ay, ax, (0, 0, 0)) for p in P]; K = [cam(np.array([o[:3]+qm(o[3:7])@p for p in cor]), ay, ax, (0, 0, 0)) for o in O[bangs(O, 6)]]
    A, k, o = fit(C+K, size, m); return A[:pts], A[pts:], O
def f01():
    for s in (21, 22, 23): C, K, O = crowd(s); C, *_ = fit(C, Z, 12); out(f"f01-crowded-{s}", S_(C, Z, .32), Z, s)
def f02():  # one throw forty-eight times, the spin off by a hair more each time
    S = []; cor = box8(34, 28, 6); W, H = V
    for i in range(48):
        r = np.random.default_rng(8); q = r.normal(size=4); O = toss(r, cor, [FLOOR(190)], (40, 60, 0), (110, -60, 0), 620, w=np.array([4., 3, -5])*(1+.0022*i), q=q); T = [cam(way(O, cor[j]), .5, .45) for j in (0, 3, 5, 6)]
        o = np.array([8+(i % 6)*34+17, 14+(i//6)*35.]); c0 = np.array([80, 100])
        S += [{"p": resample(np.c_[(t[:, :2]-c0)*.125+o+[-6, 0], t[:, 2]], .2)[:, :2], "w": .28} for t in T]
    out("f02-same-throw-48", S, V, 8)
def f03():  # rain again: more of it, on a chair nobody drew
    r = np.random.default_rng(31); B = [FLOOR(200)]+[body(0, (150+x, 160, z), np.eye(3), (4, 40, 4), 1) for x in (-34, 34) for z in (-34, 34)]+[body(0, (150, 118, 0), np.eye(3), (40, 5, 40), 1), body(0, (150, 80, -36), np.eye(3), (40, 40, 5), 1)]; C = []
    for i in range(70): O = toss(r, box8(6, 4, 3), B, (r.uniform(85, 215), r.uniform(-70, 0), r.uniform(-50, 50)), (0, 0, 0), int(r.integers(260, 420)), damp=5, spin=14, g=500); C.append(cam(way(O, np.array([6., 4, 3])), .5, .3))
    C, *_ = fit(C, V, 8); out("f03-rain-on-a-chair", S_(C, V, .35, hk=dict(g0=.5, g1=.02)), V, 31)
def f04():  # ribs streaming off a case, the case seen when it hits
    C, K, O = crowd(41, pts=8, n=1500, dims=(46, 30, 14), a=(46, 30, 14), b=(-46, 30, 14), w=(2, 3, 1), g=160, pw=1.6, room=(130, 85, 70)); S = S_(C, Z, .28)
    for c8 in K: S = minus(S, hull(c8).buffer(.6))+[{"p": e[:, :2], "w": .8} for e in solid_edges(c8)]
    out("f04-case-and-wake", S, Z, 41)
def f05():  # ribs, and crates that all agree on one space, moved into the gaps
    C, *_ = crowd(9, w=(1.2, 2.2, .5), b=(-45, 25, 12)); C, *_ = fit(C, Z, 26); r = np.random.default_rng(5)
    iso = cam_iso = np.array([[.707, 0, .707], [.408, .816, -.408], [-.577, .577, .577]]); S = stuff(r, S_(C, Z, .5), Z, 300, most=26, least=1.6, gap=.7, w=.3, wmin=.2, margin=4, R=lambda r: (iso@np.eye(3)[:, r.permutation(3)]).T, flat=(.3, .8)); out("f05-ribs-and-crates", S, Z, 5)
def f06():  # ribs whose far and near disagree, line by line
    C, *_ = crowd(22); C, *_ = fit(C, Z, 12); C = [c*[1, 1, (-1)**i] for i, c in enumerate(C)]; out("f06-depth-disagrees", S_(C, Z, .35, hk=dict(g0=.8, g1=.05, cap=4)), Z, 22)
if __name__ == "__main__":
    for n in sys.argv[1:]: globals()[n]()
