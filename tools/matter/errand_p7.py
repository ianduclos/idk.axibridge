from errand_p6 import *
def scene(seed, size, N, rad, plan, warm=150, after=60, lane=3, speed=4, turn=.12, heavy=.8, w=.9, hand=.35, rope=0, ropew=.3, stops=None, extra=0, fuss=10, gap=2, rim=8, handover=False, lap=None, colour=ink.INK, m=1.05, spread=.24, sight=.6, eager=.3):
    """plan: list of ('move', n) scatter, ('back', n) put back where it was, ('wait', ticks)"""
    r = np.random.default_rng(seed); W, H = size; T = Table(place(r, N, rad, size, m), size, rim); Th = T.things; home = {i: tuple(B.q) for i, B in enumerate(Th)}
    C = Rounds(T, r, stops=None if stops is None else list(range(min(stops, len(Th))))+list(range(len(Th), len(Th)+extra)), lane=lane, speed=speed, turn=turn, heavy=heavy, extra=[r.uniform([12, 12], [W-12, H-12]) for _ in range(extra)], sight=sight, eager=eager)
    A = Hand(r.uniform([8, 8], [W-8, H-8]), {}, r, gap=3, fuss=fuss, rope=Rope(r.uniform([4, 4], [W-4, H-4]), r.uniform([15, 15], [W-15, H-15], (rope, 2))) if rope else None)
    if speed: T.walkers = [C]
    for _ in range(warm): T.tick()
    fans = []
    for what, n in plan:
        if what == "wait":
            for _ in range(n): T.tick()
            continue
        A.goals = home if what == "back" else {i: (*r.uniform([spread*W, spread*H], [(1-spread)*W, (1-spread)*H]), r.uniform(0, 6)) for i in range(len(Th))}; A.tired = {}
        for i in range(n):
            if not A.act(T): break
            if rope: fans.append((A.tight[-1], T.t))
    for _ in range(after): T.tick()
    S = []
    if speed: S += [{"p": soft(x, 1), "w": w, "c": colour} for x in lay(T, C.tr, C.when)]
    if hand: S += [{"p": soft(x, 1), "w": hand} for x in lay(T, A.tr, A.when, over=handover)]
    for l, t in fans: S += [{"p": x, "w": ropew} for x in lay(T, l, np.full(len(l), t))]
    S = [dict(s, p=q) for s in S for q in cut(s["p"], size, 4)]
    e = [err(B.q, home[i], B.R) for i, B in enumerate(Th)]
    print(seed, "N", len(Th), "t", T.t, "laps", C.lap, "lost", C.lost, "strokes", len(S), "from home %.1f" % np.mean(e)); return S, size, T, A, C
def mk(name, *a, **k):
    if (ink.ROOT/"errand/all"/f"{name}.jpg").exists(): return
    S, z, *_ = scene(*a, **k); ink.save("errand", name, S, z, a[0], dict(a=a[1:], **k))
if __name__ == "__main__":
    mk("p09-back-1", 11, (300, 218), 7, (25, 50), [("move", 8), ("wait", 100), ("back", 24)], warm=250, extra=3, hand=0, fuss=7)
    mk("p09-back-2", 12, (218, 300), 14, (12, 40), [("move", 16), ("back", 50)], warm=200, extra=2, hand=.3, w=1.3, lane=2, fuss=6)
    mk("p10-fan-1", 13, (300, 218), 6, (18, 45), [("move", 26)], speed=0, rope=14, hand=1.2)
    mk("p10-fan-2", 14, (300, 218), 5, (25, 60), [("move", 14), ("move", 14)], speed=0, rope=9, hand=1.2, fuss=6)
    mk("p11-few-1", 15, (218, 300), 5, (45, 75), [("move", 5)], warm=60, w=2.2, hand=.5, lane=9, speed=2.5, turn=.07, extra=2)
    mk("p11-many-1", 16, (300, 218), 60, (4, 22), [("move", 60)], warm=120, w=.45, hand=.0, lane=1.2, speed=3, turn=.2, stops=10, extra=2, fuss=5)
