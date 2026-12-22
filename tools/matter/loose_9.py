from loose_ops import *; from loose_ops import _bubble
from loose_8 import machine, parts, unit, S, n
import sys
from shapely.geometry import Polygon
part = sys.argv[1] if __name__ == "__main__" else ""
def egg_loft(p, K, dep, reach=.9, step=.5):
    s = rs(p, step); d = steps(s); m = len(d); a = (np.arctan2(d[:, 1], d[:, 0]) + np.pi) % (2 * np.pi); ix = np.arange(m); o = [s]; k0 = 0
    for i, k in enumerate(np.geomspace(1, max(2, m * reach), K).astype(int)): _bubble(a, ix, int(k - k0)); k0 = k; o.append(lay(d[ix], s[0]) + np.array(dep) * (i + 1))
    return o
if part == "a":
    P = parts(machine(), 1., 1); o = []; w = []
    for p in P:
        if len(p) < 5: continue
        q = p + (p.mean(0) - 105) * 1.5; L = np.hypot(*steps(p).T).sum(); K = int(np.clip(L / 14, 3, 16)); z = egg_loft(q, K, (1.5, 1.1), .35); o += z; w += [.5] + [.2] * K
    out("i01-exploded-towards-eggs", o, Q, w=w)
    P = parts(machine("Marija", 5000, 6500, "Head", "RightFoot", 1600, (1, 2)), 1., 2); o = []; w = []
    for p in P:
        if len(p) < 5: continue
        q = p + (p.mean(0) - 105) * [.3, 1.9]; L = np.hypot(*steps(p).T).sum(); K = int(np.clip(L / 9, 3, 34)); z = egg_loft(q, K, (0, 1.), .6); o += z; w += [.45] + [.18] * K
    out("i02-lifted-towards-eggs", o, V, w=w)
if part == "b":
    # supply changes along the line: suitcase, then page, then rope sheet
    T = unit(one("tool", "r1-seed01"), n); x = unit(clip3("Cristel", 7000, 8200, "LeftHand", "RightLeg")[:, [0, 1]], n); r = np.random.default_rng(3)
    mix = lambda A, Bb: lay(np.where((r.random(n) < np.clip(np.linspace(-.3, 1.3, n), 0, 1))[:, None], steps(Bb), steps(A)), A[0])
    q = borrow(x, mix(S, T), 1600); out("i03-supply-changes", [q], Q, .35); s = rs(fit([rs(thin(q), .35)], (0, 0, 210, 210))[0], .3); out("i04-supply-changes-uncrossed", [thin(z) for z in uncross(s, 1.3)], Q, .4)
    x = unit(clip3("Amber", 8000, 9500, "RightHand", "Hips")[:, [0, 1]] * [1, -1], n); q = borrow(x, mix(T, S), 1300); s = rs(fit([rs(thin(q), .35)], (0, 0, 270, 190))[0], .3); out("i05-supply-changes-b", [thin(z) for z in uncross(s, 1.2)], H, .4)
if part == "c":
    # crowded: three times as long
    m = 30000; x = unit(clip3("Marija", 5000, 8000, "RightHand", "LeftFoot", 3)[:, [0, 1]] * [1, -1], m); S2 = unit(rs(one("tool", "p2-ridge_errand"), .1), m); q = borrow(x, S2, 1500)
    s = rs(fit([rs(thin(q), .35)], (0, 0, 272, 190))[0], .25); out("i06-crowded-uncrossed", [thin(z) for z in uncross(s, .7)], H, .3)
    P = parts(s, 1., 4, .7); print(len(P)); out("i07-crowded-in-parts-spread", [p + (p.mean(0) - [136, 95]) * [2., 1.4] for p in P], (420, 290), .35)
    # laid out in a row by size, like a tray of finds
    P = [p for p in P if len(p) > 5]; P = sorted(P, key=lambda p: -np.ptp(p, axis=0).max())[:70]; o = []; x0 = y0 = h = 0
    for p in P:
        a, b = np.ptp(p, axis=0)
        if x0 + a > 420: x0 = 0; y0 += h + 7; h = 0
        o.append(p - p.min(0) + [x0, y0]); x0 += a + 7; h = max(h, b)
    out("i08-tray", o, (300, 300), .3)
if part == "d":
    z = np.load(ROOT / "loose" / "stork.npz"); m = 9000
    for k, nm in (("217_175", "i09-stork"), ("218_272", "i10-stork-in-parts")):
        q = borrow(unit(z[k][:, 1:3] * [1, -1], m), unit(S, m), 1500); s = rs(fit([rs(thin(q), .3)], (0, 0, 210, 210))[0], .3); P = uncross(s, 1.2) if nm == "i09-stork" else [p + (p.mean(0) - 105) * .9 for p in parts(s, 1., 5)]; out(nm, [thin(p) for p in P], Q, .4)
