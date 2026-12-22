"""Matter round 3, surface: TIED.

Two hands each have rows to write on the same sheet. They are tied together by a string that is too short. Each goes after its own
next mark; the string drags the other off its line. When one has finished, or has not yet begun, it is simply towed. Before, during
and after are all on the one sheet: calm rows where a hand was free, hammocks and slashes where it was not.

    .local/gesture/.venv/bin/python tools/matter/surface_tied_gen.py --seed 5 --count 3 --set string=40
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from surface_f import *
from surface_gen import main, _act

PARAMS = dict(
    string=dict(default=-1., min=8., max=200., help="Length of the string between the two hands in mm; the sheet is 300 long, so anything under 150 is a fight (-1: the seed picks)."),
    marks=dict(default=9., min=4., max=16., help="Width of one mark in mm; large marks and few rows leave air to see each sag."),
    weight=dict(default=-1., min=.2, max=5., help="How much heavier the second hand is than the first: the heavy one keeps its rows, the light one is flung (-1: the seed picks)."),
    rows=dict(default=-1, min=-1, max=30, help="How many rows each hand has to write before it stops and leaves the sheet bare (-1: the seed gives each hand its own number, three to nine)."),
    stubborn=dict(default="auto", choices=["auto", "no", "yes"], help="Whether a hand dragged off its line keeps trying for every mark (a long towed zigzag) or gives the rest up (auto: stubborn one time in five)."),
    cross=dict(default="auto", choices=["auto", "rows", "columns"], help="Whether the second hand writes rows like the first, or columns across them."),
    start=dict(default="auto", choices=["auto", "apart", "together", "corners"], help="Where the hands begin: at the two ends of the sheet, at the same place, or in opposite corners."),
    pull=dict(default=.02, min=.003, max=.08, help="How hard the string pulls once it is taut: low is elastic and slow, high snatches."),
)


def _wave(r):
    """A mark that goes forward only: it cannot close a loop, so twenty of them in a row are not a letter."""
    n = int(r.integers(2, 5)); x = np.sort(r.uniform(.08, .92, n)); y = r.choice([-1.1, -.8, -.45, .25, .5], n) * r.choice([1, 1, -1]); return np.vstack([[0, 0], np.c_[x, y], [1, 0]])


@njit(cache=True)
def _tied2(A_, B_, m0, m1, late, L, k, giveup, dt=.25, nmax=1200000):
    P = np.empty((2, nmax, 2)); S = np.zeros((2, 200, 4)); x = np.empty((2, 2)); v = np.zeros((2, 2)); x[0] = A_[0]; x[1] = B_[0]; ix = np.ones(2, np.int64); since = np.zeros(2); n = 0; ms = (m0, m1); missed = np.zeros(2, np.int64)
    for h in range(2):
        for z in range(200): S[h, z, :2] = x[h]
    while n < nmax and (ix[0] < len(A_) or ix[1] < len(B_)):
        d = x[1] - x[0]; l = np.sqrt((d**2).sum()) + 1e-9; pull = max(0., l - L) * k
        for h in range(2):
            T_ = A_ if h == 0 else B_; m = ms[h]; f = d / l * pull * (1 - 2 * h)
            if ix[h] < len(T_):
                t = T_[ix[h]]; s = S[h, (n - late) % 200]; e = t - s[:2]; r = np.sqrt((e**2).sum()) + 1e-9; g = e / r * min(np.sqrt(2 * r / 3.4) * .9, 5.) - s[2:]; G = np.sqrt((g**2).sum()) + 1e-9; f = f + g / G * min(1., 4 * G) * min(m / 3.4, 1.6); since[h] += 1; q = t - x[h]
                if (q**2).sum() < 1.6: ix[h] += 1; since[h] = 0; missed[h] = 0
                elif since[h] > 70:
                    ix[h] += 1; since[h] = 0; missed[h] += 1
                    if missed[h] >= giveup: ix[h] = len(T_)                 # dragged off its line too long: it gives the rest up
            v[h] += dt * (f - .06 * v[h]) / m; x[h] += dt * v[h]
        for h in range(2): S[h, (n + 1) % 200, :2] = x[h]; S[h, (n + 1) % 200, 2:] = v[h]; P[h, n] = x[h]
        n += 1
    return P[:, :n].copy()


def generate(seed, **params):
    p = {k: v["default"] for k, v in PARAMS.items()}; p.update(params); r = rg([seed, 3]); W, H = (218, 300) if r.random() < .65 else (300, 218)
    rope = float(p["string"]) if p["string"] > 0 else float(r.choice([30, 40, 52, 66, 85, 120])); wt = float(p["weight"]) if p["weight"] > 0 else float(r.choice([.35, .6, 1., 1., 1.8, 3.2])); na, nb = (int(p["rows"]),) * 2 if p["rows"] > 0 else (int(r.integers(3, 10)), int(r.integers(3, 10))); stub = p["stubborn"] == "yes" or (p["stubborn"] == "auto" and r.random() < .2)
    cross = p["cross"] if p["cross"] != "auto" else r.choice(["rows", "rows", "columns"]); start = p["start"] if p["start"] != "auto" else r.choice(["apart", "together", "corners"]); w = float(p["marks"]); gap = w * 1.55
    a, b = _wave(rg([seed, 1])), _wave(rg([seed, 2])); fl = lambda L, first=0: np.vstack([q if (i + first) % 2 == 0 else q[::-1] for i, q in enumerate(L)]); sm = lambda L: [res(wrist(q, 3., 2.), 1.6) for q in L]
    Ra = sm(rows(a, W - 14, H - 16, w, w * .75, gap, 7, 7))
    if cross == "rows": Rb = sm(rows(b, W - 14, H - 16, w, w * .75, gap, 7, 7 + gap * .5))
    else: Rb = [q[:, ::-1] * [-1, 1] + [W, 0] for q in sm(rows(b, H - 16, W - 14, w, w * .75, gap, 8, 7))]
    na = min(na, len(Ra)); oa = int(r.integers(0, len(Ra) - na + 1)); Ra = Ra[oa:oa + na]; nb = min(nb, len(Rb)); o = int(r.integers(0, len(Rb) - nb + 1))
    if start == "apart": Rb = Rb[::-1][o:o + nb]; Fb = fl(Rb)
    elif start == "together": Rb = Rb[o:o + nb]; Fb = fl(Rb)
    else: Rb = Rb[::-1][o:o + nb]; Fb = fl(Rb, 1)
    P = _tied2(fl(Ra), Fb, 3.4, 3.4 * wt, 3, rope, float(p["pull"]), 10**9 if stub else 16); return [dict(p=P[0][::2], w=.3), dict(p=P[1][::2], w=.3, c=RED)], (W, H)


if __name__ == "__main__": main(generate, "surface_tied_gen", PARAMS)
