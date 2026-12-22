from r11_elsewhere_lib import *
def q01_thread_wound_twice():
    "A thread was dyed while it lay in one shape and then laid again a millimetre and a half wider; the picture went with the thread."
    W, H = 760, 560; Z = hand("matisse", 7, 2.2, (120, 60, 500, 420)); L, n = faces(Z, W, H, 5, .5, 200); print("faces", n); b = Wire(Z); col = np.r_[0, 1 + np.arange(n) % 3]
    pic = lambda q: np.where(b.near(q)[0] < 5, 4, col[L.at(q, 0).astype(int)]); a = zigzag(20, 740, 20, 540, 1.6); d = dye(a, pic); z = zigzag(20, 741.5, 20, 540, 1.6)
    return inked(z, rewind(z, d), [(YELLOW, .4), (RED, .4), (BLUE, .4), (GREEN, .4), (INK, .4)]), (W, H)
def q02_cutting_sheet():
    "Ten unrelated kept drawings on one sheet to save paper; each lies where most of its line is already drawn by another."
    W, H = 800, 580; r = np.random.default_rng(4); names = ["marden", "matisse", "river_oxbow", "hokusai", "ingres", "aaron", "mime_mantis"]; P = []
    for i in range(10): z = [430, 330, 380, 240, 300, 200, 260, 170, 220, 140][i]; P.append(hand(names[i % 7], 11 + i * 3, r.uniform(.8, 1.6), (0, 0, z, z)))
    N = nest(P, W, H, 3); C = [INK, RED, BLUE, INK, GREEN, RED, INK, BLUE, INK, RED]; K = [[1e6, 1], [9, 2], [1.2, 1.8], [7, 1.6, 1, 1.6], [3, 2], [14, 2, 1, 2, 1, 2], [2, 1, 2, 5], [5, 1], [.6, 3], [20, 4]]
    return [dict(p=x, w=.45, c=C[i]) for i, q in enumerate(N) for p in q for g in range(3) for x in coded(res(grade(p, q, g), .4), K[i])], (W, H)
def grade(p, q, g): a = np.vstack(q); c = a.mean(0); return p + (p - c) * [.022, .035] * g
def q03_single_track():
    "Every line is a journey; time runs down the paper. Opposite journeys may only cross at a station, and a hidden body has closed the track for a while."
    W, H = 640, 820; r = np.random.default_rng(2); S = 20 + 600 * np.r_[0, np.sort(r.uniform(.04, .96, 13)), 1]; Z = haze(chimera(12, W, H, 2, .8), W, H, 16, 5); st = []
    for t in np.arange(-0, H, 5.2): st += [(t + r.uniform(0, 3), 1, float(r.choice([1.2, 2.2, 4.])), 0), (t + r.uniform(0, 3), -1, float(r.choice([1.2, 2.2, 4.])), 1)]
    T = traffic(S, H - 20, st, lambda x, t: Z.at(A([[x, t]]))[0] > .45); return [dict(p=p + [0, 10], w=.4, c=[RED, BLUE][k]) for p, k in T], (W, H)
if __name__ == "__main__": run(globals())
