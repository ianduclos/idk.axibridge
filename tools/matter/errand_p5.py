from errand_table import *
BLUE, RED, GRN = "#205EA6", "#AF3029", "#66800B"
def big(r, s):
    a = np.sort(r.uniform(0, 2*np.pi, int(r.integers(4, 8)))); return np.c_[np.cos(a), np.sin(a)*r.uniform(.5, 1)]*s*r.uniform(.8, 1.1, (len(a), 1))
def moved(seed, N, rad, size, acts, ncheck=1, wcheck=.9, wh=.35, thick=None, sp=1.6, turn=.09, showhand=True):
    r = np.random.default_rng(seed); W, H = size
    Th = []
    for i in range(4000):
        if len(Th) == N: break
        R = r.uniform(*rad); q = (*r.uniform([R*.8, R*.8], [W-R*.8, H-R*.8]), r.uniform(0, 6)); B = Thing(shape(r, R) if r.random() < .5 else big(r, R), q, r)
        if all(B.poly().distance(b.poly()) > 2 for b in Th): Th.append(B)
    T = Table(Th, size); g = {i: (*r.uniform([.2*W, .2*H], [.8*W, .8*H]), r.uniform(0, 6)) for i in range(len(Th))}
    A = Hand(r.uniform([5, 5], [W-5, H-5]), g, r, gap=3, fuss=12); ch = [Checker(r.uniform([20, 20], [W-20, H-20]), T, r, speed=sp, turn=turn) for _ in range(ncheck)]
    T.walkers = ch
    for i in range(acts):
        if not A.act(T): break
    S = []
    for c in ch: S += [{"p": soft(x, 1), "w": wcheck} for x in lay(T, c.tr, c.when)]
    if showhand: S += [{"p": soft(x, 1), "w": wh} for x in lay(T, A.tr, A.when, over=False)]
    print(seed, len(Th), T.t, [c.found for c in ch], len(S)); return S, size, T, A, ch
if __name__ == "__main__":
    for n, a in (("a", (1, 7, (22, 45), (300, 218), 16)), ("b", (2, 24, (7, 22), (218, 300), 40)), ("c", (3, 5, (40, 70), (300, 218), 9))):
        if (ink.ROOT/"errand/all"/f"p07-moved-{n}.jpg").exists(): continue
        S, z, *_ = moved(*a); ink.save("errand", f"p07-moved-{n}", S, z, a[0])
    S, z, *_ = moved(4, 9, (15, 50), (300, 218), 20, ncheck=1, wcheck=1.8, showhand=False); ink.save("errand", "p07-moved-d", S, z, 4)
