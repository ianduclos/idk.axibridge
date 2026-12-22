from errand_table import *
BLUE, RED, GRN = "#205EA6", "#AF3029", "#66800B"
def contest(seed):   # one large thing, two hands, two ideas
    r = np.random.default_rng(seed); size = (300, 218); B = Thing(shape(r, 42), (150, 109, r.uniform(0, 6)), r); T = Table([B], size)
    A = Hand((20, 30), {0: (85, 75, 0.)}, r, gap=5, turn=1); C = Hand((285, 200), {0: (215, 140, 2.5)}, r, gap=9, turn=0)
    for i in range(9):
        for _ in range(int(r.integers(1, 3))): A.act(T)
        for _ in range(int(r.integers(1, 3))): C.act(T)
    return [{"p": A.line(), "w": .5}, {"p": C.line(), "w": .5, "c": BLUE}, {"p": drag(B, B.shp[0]), "w": 1.7}], size
def tidy(seed):      # many small, knocked about, two hands
    r = np.random.default_rng(seed); size = (218, 300); N = 14
    Th = [Thing(shape(r, r.uniform(5, 16)), (*r.uniform([30, 40], [190, 260]), r.uniform(0, 6)), r) for _ in range(N)]; T = Table(Th, size)
    A = Hand((10, 290), {i: (55+3*i, 40+16*i, 0) for i in range(N)}, r, gap=2.5); C = Hand((200, 10), {i: (150+30*math.cos(i*.9), 200+30*math.sin(i*.9), i) for i in range(0, N, 2)}, r, gap=4, turn=1)
    for i in range(34): A.act(T); C.act(T) if i % 3 == 0 else 0
    return [{"p": A.line(), "w": .4}, {"p": C.line(), "w": .9}] + [{"p": x, "w": .3, "c": RED} for x in (drag(b, b.shp[0]) for b in Th) if x is not None], size
def roped(seed):     # a hand on a rope that catches on corners
    r = np.random.default_rng(seed); size = (300, 218)
    Th = [Thing(shape(r, s), (*r.uniform([50, 40], [250, 180]), r.uniform(0, 6)), r) for s in (38, 20, 9, 7)]; T = Table(Th, size)
    R = Rope((6, 212), r.uniform([40, 30], [260, 190], (12, 2))); A = Hand((6, 212), {i: (*r.uniform([50, 40], [250, 180]), 0) for i in range(4)}, r, gap=4, rope=R)
    for i in range(22): A.act(T)
    return [{"p": A.line(), "w": 1.2}] + [{"p": l, "w": .3} for l in A.tight], size
if __name__ == "__main__":
    for f in (contest, tidy, roped):
        for s in (1, 2):
            S, z = f(s); ink.save("errand", f"p06-{f.__name__}-{s}", S, z, s)
