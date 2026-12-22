from loose_ops import *
import sys
from loose_ops import _bubble
n = 14000; unit = lambda z, m=n: nsteps(fit([z], (0, 0, 200, 200))[0], m)
S = unit(rs(one("tool", "p2-ridge_errand"), .1)); hd = unit(clip3("Anna", 6000, 7500, "RightHand", "LeftFoot")[:, [0, 2]])
part = sys.argv[1]
if part == "a":
    # the slider: same two drawings, longer and longer stretches
    o = []
    for i, w in enumerate(np.geomspace(60, n, 20).astype(int)):
        q = borrow(hd, S, w); o.append(fit([q], (8 + (i % 5) * 83, 8 + (i // 5) * 72, 82 + (i % 5) * 83, 72 + (i // 5) * 72))[0])
    out("f01-suitcase-learns-to-dance", o, (420, 292), .28, m=8)
    # the slider as depth
    o = [borrow(hd, S, int(w)) + np.array([5.5, 2.2]) * i for i, w in enumerate(np.geomspace(300, 5000, 26))]; out("f02-slider-as-depth", o, H, .22)
    # window grows along the line
    d = []; i = 0
    while i < n - 1:
        w = int(80 * (n / 3 / 80) ** (i / n)); q = borrow(hd[i:i + w + 1], S[i:i + w + 1]); d.append(steps(q)); i += w
    out("f03-changes-its-mind", [lay(np.vstack(d), S[0])], H, .35)
if part == "b":
    # several limbs, one body, one moment, one supply of steps
    for nm, who, a, b, paper, w in (("f04-four-limbs", "Marija", 5000, 6000, "Hips", 2000), ("f05-four-limbs-b", "Amber", 8000, 9000, "Hips", 3500)):
        o = [];
        for pen in ("RightHand", "LeftHand", "RightFoot", "LeftFoot"):
            z = clip3(who, a, b, pen, paper)[:, [0, 1]] * [1, -1]; o.append((z, np.hypot(*steps(z).T).sum()))
        k = 9000 / max(l for _, l in o); P = [borrow(nsteps(z, int(l * k)), S[:int(l * k) + 1], w) for z, l in o]
        # one step = one length for all limbs: rescale so that they keep their true sizes
        out(nm, P, V, w=[.3, .3, .6, .6])
if part == "c":
    A = unit(chain(logged("edge", "a-solids-3")[0])); T = unit(one("tool", "r1-seed01")); 
    h2 = unit(clip3("Marija", 5000, 6500, "Head", "RightFoot")[:, [1, 2]]); h3 = unit(clip3("Cristel", 7000, 8200, "LeftHand", "RightLeg")[:, [0, 1]])
    out("f06-dance-with-solid-steps", [borrow(h2, A, 2400)], V, .35); out("f07-dance-with-page-steps", [borrow(h3, T, 2400)], Q, .3)
    out("f08-dance-with-suitcase-2", [borrow(h2, S, 1600)], Q, .35); out("f09-dance-with-suitcase-3", [borrow(h3, S, 1600)], Q, .35)
