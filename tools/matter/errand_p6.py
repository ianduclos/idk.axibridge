from errand_p5 import *
def place(r, N, rad, size, m=.9, gap=2, kind=None):
    Th = []; W, H = size
    for i in range(6000):
        if len(Th) == N: break
        R = r.uniform(*rad)*(1-.5*i/6000); q = (*r.uniform([R*m, R*m], [W-R*m, H-R*m]), r.uniform(0, 6)); B = Thing(shape(r, R) if r.random() < .4 else big(r, R), q, r)
        if all(B.poly().distance(b.poly()) > gap for b in Th): Th.append(B)
    return Th
def round_(seed, N, rad, size, acts, lane=3, speed=4, turn=.1, w=.9, hand=.35, warm=150, after=0, stops=None, m=1.0, give=2., **k):
    r = np.random.default_rng(seed); W, H = size; T = Table(place(r, N, rad, size, m), size); Th = T.things
    g = {i: (*r.uniform([.22*W, .22*H], [.78*W, .78*H]), r.uniform(0, 6)) for i in range(len(Th))}
    A = Hand(r.uniform([8, 8], [W-8, H-8]), g, r, gap=3, fuss=14); C = Rounds(T, r, stops=None if stops is None else range(min(stops, len(Th))), lane=lane, speed=speed, turn=turn, give=give, **k); T.walkers = [C]
    for _ in range(warm): T.tick()
    for i in range(acts):
        if not A.act(T): break
    for _ in range(after): T.tick()
    S = [{"p": soft(x, 1), "w": w} for x in lay(T, C.tr, C.when)]
    if hand: S += [{"p": soft(x, 1), "w": hand} for x in lay(T, A.tr, A.when, over=False)]
    print(seed, len(Th), T.t, "laps", C.lap, "lost", C.lost, len(S)); return S, size, T, A, C
if __name__ == "__main__":
    J = dict(a=(1, 6, (25, 48), (300, 218), 9), b=(2, 8, (20, 40), (218, 300), 14), c=(3, 4, (45, 70), (300, 218), 5), d=(4, 16, (8, 45), (300, 218), 20))
    K = dict(a={}, b=dict(lane=1.6, w=.5), c=dict(lane=5, w=1.8, hand=0, turn=.05), d=dict(lane=2.5, stops=6, turn=.2))
    for n in J: S, z, *_ = round_(*J[n], **K[n]); ink.save("errand", f"p08-round-{n}", S, z, J[n][0], K[n])
