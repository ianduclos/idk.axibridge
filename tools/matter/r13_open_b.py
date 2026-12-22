from r13_open_lib import *
from r13_open_storks import flock
from r13_open_a import wander
C5 = (INK, INK, BLUE, INK, RED)
def ruledsheet(q, W, H, most, copies=2, pitch=1.4, w=.35, cols=C5, r0=1.5, grow=0, name="", box=None, frame_=None, ends=None):
    P = Pegs(q[0], frame_ or (0, -1, W, H + 1)); ruled(P, copies); i = stir(P, q[1:], most); print(name, "steps", i, "of", len(q) - 1, "strands", P.total(), flush=True)
    if grow: print("swell", swell(P, pitch, r0, grow, box=box or (25, 25, W - 25, H - 25)), P.total())
    L = lay(P, pitch, r0, ends=ends or (6, H - 6)); n = P.k; S = [dict(p=soften(z), w=w, c=cols[k * len(cols) // n]) for k, z in L]; print(P.info, passes(S, (W, H)), ink_time(S), flush=True); return P, S
def b1():
    W, H = 900, 640; k = 900 / 700; q = [z * k for z in wander(40, 700, 498, 40, 9, 3, 30)]; P, S = ruledsheet(q, W, H, 9000, 1, 1.4); look("b1", S, (W, H)); return S, (W, H)
def b1s():
    W, H = 900, 640; k = 900 / 700; q = [z * k for z in wander(40, 700, 498, 40, 9, 3, 30)]; P, S = ruledsheet(q, W, H, 9000, 1, 1.4, grow=80); look("b1s", S, (W, H)); return S, (W, H)
def b2():
    "storks asleep"
    W, H = 640, 640; g, n, q = flock("2015-06-24", "2015-06-26", 300); a = q.reshape(-1, 2); print(np.round(np.ptp(q[0], 0), 3), n)
    q = q + np.random.default_rng(0).normal(0, 1e-5, q.shape); f = frame(q, .4); P = Pegs(q[0], f); ruled(P, 6); i = stir(P, q[1:], 4000); print(str(np.datetime64(int(g[i]), "s")), P.total(), P.p[:6])
    c = P.p[:6].mean(0); s = P.p[:6]; print("spread km", np.ptp(s, axis=0))
def b3():
    "bells"
    n = 8; W, H = 900, 640; x = np.linspace(110, W - 110, n); rows_ = [list(range(n))]; r = rows_[0]
    def ch(r, places):
        r = r[:]; i = 0
        while i < n:
            if i in places or i + 1 >= n: i += 1
            else: r[i], r[i + 1] = r[i + 1], r[i]; i += 2
        return r
    pn = ([()] + [(0, 7)]) * 7 + [()] + [(0, 1)]      # plain bob major: x18 x18 ... 12
    for _ in range(1): 
        for p in pn: r = ch(r, p); rows_.append(r)
    y0 = H / 2; q = []; rr = np.random.default_rng(1)
    def pos(r): z = np.zeros((n, 2)); z[r, 0] = x; z[r, 1] = y0 + rr.normal(0, .5, n); return z
    z = pos(rows_[0]); q.append(z)
    for t, (a, b) in enumerate(zip(rows_, rows_[1:])):
        sl = [None] * n
        for h in np.linspace(0, np.pi, 7)[1:]:
            z = np.zeros((n, 2))
            for bell in range(n):
                i, j = a.index(bell), b.index(bell); m = (x[i] + x[j]) / 2; rad = (x[i] - x[j]) / 2; sg = 1 if min(i, j) % 2 == 0 else -1; z[bell] = [m + rad * np.cos(h), y0 + abs(rad) * np.sin(h) * np.sign(rad) * sg + rr.normal(0, .05)]
            q.append(z)
        P = None
    P = Pegs(q[0], (0, -1, W, H + 1)); P.loop({0, 1, 2, 3})
    for i, z in enumerate(q[1:]):
        P.move(z)
        if i % 6 == 5: print(i // 6 + 1, rows_[i // 6 + 1], P.total())
def s1():
    S, size = b1(); put("n01-ruled-sheet-stirred", S, size, "Forty pegs wander about on a sheet of ruled paper and take the 41 lines with them; colour is the height at which a line began, and no line ever crosses another.")
if __name__ == "__main__":
    for a in sys.argv[1:]: globals()[a]()
