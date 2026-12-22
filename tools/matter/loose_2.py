"""Probes of ideas 6 to 10."""
from loose_body import *
from scipy.optimize import minimize
# 9 paper on a body
B = bvh(C / "dance/e2mb-unusual/Anna_Raiola.bvh", 2, 6000, 9000); print(B[0])
js = [j for j in B[0] if not any(x in j for x in ("Index", "Thumb", "Middle", "Ring", "Pinky"))][:22]
pick = [j for j in js if any(x in j for x in ("Head", "Hand", "Foot", "ForeArm", "Leg", "Hips"))][:8]; print(pick)
o = []
for a, p in enumerate(pick):
    for b, q in enumerate(pick):
        if p == q: continue
        x = rel(B, p, q); x = x - x.mean(0); u, s, v = np.linalg.svd(x, full_matrices=False); y = x @ v[:2].T
        o.append({"p": fit([y], (6 + a * 27, 6 + b * 27, 30 + a * 27, 30 + b * 27))[0], "w": .15})
zz("b01-paper-on-a-body-all-pairs", o, size=(228, 228))
x = rel(B, "RightHand", "LeftFoot")[:1200]; zz("b02-right-hand-on-left-foot", fit([x[:, [0, 2]]], (20, 20, 280, 198)), pen=.35)
# 10 x and y out of step
g, _ = logged("tool", "p1-wheel_boxes"); print([len(k) for k in g])
g0, _ = logged("rope", "f-past-2"); 
s = rs(fit([max(logged("tool", "p2-ridge_errand")[0], key=len)], (0, 0, 60, 43))[0], .1); o = []
for i, lag in enumerate([0, 6, 15, 30, 55, 90, 140, 210, 300, 430, 600, 900]):
    q = np.c_[s[:, 0], np.roll(s[:, 1], lag)][lag:]; o.append({"p": q + [12 + (i % 4) * 72, 12 + (i // 4) * 68], "w": .2})
zz("b03-out-of-step", o)
# 8 two drawings of one thing: x,z from A, x,y from B; share x by rank along the line
def norm(p): return (p - p.mean(0)) / np.abs(p - p.mean(0)).max()
A = norm(rs(logged("tool", "p3-ledger_aim")[0][0], .3)); D = norm(rs(max(logged("tool", "r1-seed01")[0], key=len), .3))
n = 9000; t = np.linspace(0, 1, n); f = lambda P: np.c_[np.interp(t, np.linspace(0, 1, len(P)), P[:, 0]), np.interp(t, np.linspace(0, 1, len(P)), P[:, 1])]
A, D = f(A), f(D); o = []
for i, th in enumerate(np.linspace(0, np.pi / 2, 9)):
    q = np.c_[A[:, 0] * np.cos(th) + D[:, 0] * np.sin(th), A[:, 1] * np.cos(th) + D[:, 1] * np.sin(th)]
    o.append({"p": q * 32 + [42 + (i % 3) * 72, 42 + (i // 3) * 72], "w": .2})
zz("b04-from-one-drawing-round-to-another", o, size=(228, 228))
