"""Three things far apart, tried rough: storks as pegs; counterpoint; sound laws."""
import sys, csv, numpy as np
from between import *
from r13_open_pegs import *
T = "r13-open"; WORK = OUT / T / "work"
def storks():
    f = ROOT / ".local/gesture/corpus/animal/movebank-lifetrack-stork-sicily/stork-gps.csv"; d = {}
    for r in csv.DictReader(open(f)):
        if r["location-long"] and r["visible"] == "true": d.setdefault(r["individual-local-identifier"], []).append((np.datetime64(r["timestamp"][:19].replace(" ", "T")).astype("datetime64[s]").astype(float), float(r["location-long"]), float(r["location-lat"])))
    return {k: A(sorted(v)) for k, v in d.items()}
def t1():
    d = storks()
    for k, v in d.items(): print(k[:14], len(v), str(np.datetime64(int(v[0, 0]), "s"))[:10], str(np.datetime64(int(v[-1, 0]), "s"))[:10], v[:, 1:].min(0).round(2), v[:, 1:].max(0).round(2))
def counterpoint(n, V, seed, span=22, beam=400):
    """Voices as lines: x = beat, y = pitch. Consonant distances only on strong beats; two voices may never keep a perfect distance from beat to beat; leaps must be answered by a step back."""
    r = np.random.default_rng(seed); cons = {0, 3, 4, 7, 8, 9}; perf = {0, 7}; scale = {0, 2, 4, 5, 7, 9, 11}
    pit = [p for p in range(-24, 25) if p % 12 in scale]; voices = []
    for v in range(V):
        c0 = -16 + 32 * v / max(1, V - 1); B = [(0., [p]) for p in pit if abs(p - c0) < 5]
        for t in range(1, n):
            N = []
            for cost, h in B:
                for p in pit:
                    m = p - h[-1]
                    if abs(m) > 9 or m == 0 or abs(m) == 6: continue
                    c = cost + abs(m) * .12 + abs(p - c0) * .03 + r.random() * .9
                    if len(h) > 1 and abs(h[-1] - h[-2]) > 4: c += 3 * (m * (h[-1] - h[-2]) > 0) + 1.5 * (abs(m) > 2)
                    if p in h[-6:]: c += .5
                    ok = True
                    for w in voices:
                        a, b = (h[-1] - w[t - 1]), (p - w[t])
                        if abs(b) % 12 in perf and np.sign(m) == np.sign(w[t] - w[t - 1]): ok = False; break   # no hidden or open parallels
                        if abs(b) % 12 not in cons: c += 1.5 if t % 2 else 6
                        c += .4 * (a == b)
                    if ok: N.append((c, h + [p]))
            N.sort(key=lambda z: z[0]); B = N[:beam]
        voices.append(B[0][1])
    return voices
def t2():
    S = []
    for j in range(5):
        for v, c in zip(counterpoint(56, 5, j), (INK, RED, BLUE, GREEN, INK)): S.append(dict(p=res(np.c_[10 + np.arange(56) * 7, 45 + j * 66 - A(v) * 1.3], .5), w=.6, c=c))
    draw(S, (405, 350), 1400).save(WORK / "try-counterpoint.jpg")
def t3():
    "Sound laws: a hand cut into steps, each step a sound (turn class, length class). Laws are regular and blind: they change EVERY step standing in the same surroundings, one law after another."
    p = res(hand("marden", 4, 3., (0, 0, 260, 200))[0], 3.); d = np.diff(p, axis=0); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0])); k = np.diff(a); q = np.round(k / .16).astype(int).clip(-4, 4); r = np.random.default_rng(5); S = []
    print("sounds", np.unique(q, return_counts=True))
    for n, c in enumerate([INK, RED, BLUE, GREEN]):
        w = q.copy()
        for law in range(n * 3):
            x = r.integers(-2, 3); lft = r.integers(-1, 2); y = r.integers(-4, 5); m = (w == x) & (np.sign(np.roll(w, 1)) == lft); w = np.where(m, y, w); print(n, "law", x, "->", y, "after", lft, m.sum())
        th = a[0] + np.r_[0, np.cumsum(w * .16)]; z = np.cumsum(np.c_[np.cos(th), np.sin(th)] * 3, axis=0); S += [dict(p=x, w=.5, c=c) for x in fit([z], (10 + 205 * (n % 2), 10 + 160 * (n // 2), 185, 145))]
    draw(S, (410, 320), 1400).save(WORK / "try-soundlaws.jpg")
if __name__ == "__main__":
    for a in sys.argv[1:]: globals()[a]()
