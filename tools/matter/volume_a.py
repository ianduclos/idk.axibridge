"""probes A: free lines in space that meet hidden bodies"""
from volume import *
Z = (300, 218); V = (218, 300)
def lines(C, size, w=.35, h=True, hk={}):
    C3 = [soft(c[:, :3], 2) for c in C]; ok = halo(C3, size, **hk) if h else [np.ones(len(c), bool) for c in C3]
    return [{"p": q, "w": w} for c, o in zip(C3, ok) for q in runs(c[:, :2], o & inside(c, size))]
# 1 one line, one body, no tricks
r = np.random.default_rng(1); B = some(r, 1, Z, (55, 60), (0,), 0, .45); out("a01-one-line-one-box", lines(throw(r, B, 1, 9000, Z, grip=400), Z, h=False), Z, 1)
# 2 same but nearer interrupts farther
r = np.random.default_rng(1); B = some(r, 1, Z, (55, 60), (0,), 0, .45); out("a02-with-depth", lines(throw(r, B, 1, 9000, Z, grip=400), Z, hk=dict(g0=.8, g1=.05, cap=4)), Z, 1)
# 3 three bodies few very stiff lines
r = np.random.default_rng(3); B = some(r, 4, V, (25, 50)); out("a03-stiff-four-bodies", lines(throw(r, B, 14, 1500, V, turn=.02, corr=80, stiff=300, grip=150), V), V, 3)
# 4 hidden: bodies opaque, lines behind vanish; lines in front pass
r = np.random.default_rng(4); B = some(r, 5, Z, (22, 50)); C = throw(r, B, 40, 900, Z, turn=.02, corr=60, stiff=200, grip=60)
S = []
for c in C:
    c3 = soft(c[:, :3], 2); S += [{"p": q[:, :2], "w": .35} for q in runs(c3, seen(B, 0., c3, 160., .8) & inside(c3, Z))]
out("a04-opaque", S, Z, 4)
# 5 only what touches a body is drawn: contact pieces, no flight
r = np.random.default_rng(5); B = some(r, 3, Z, (35, 60)); C = throw(r, B, 30, 1500, Z, grip=60, turn=.02, stiff=200)
out("a05-contact-only", [{"p": soft(q[:, :2], 1), "w": .4} for c in C for q in runs(c, (c[:, 3] > 0) & inside(c, Z), 16)], Z, 5)
# 6 the reverse: only flight, touching is blank
out("a06-flight-only", [{"p": soft(q[:, :2], 1), "w": .35} for c in C for q in runs(c, (c[:, 4] > 2) & inside(c, Z), 16)], Z, 5)
# 7 ring + capsule, contact heavy, flight thin
r = np.random.default_rng(7); B = np.array([body(3, (110, 160, 0), rotm(r), (52, 0, 17)), body(2, (120, 140, 0), rotm(r), (80, 0, 10))]); C = throw(r, B, 8, 2600, V, grip=300, turn=.02, stiff=150)
S = []
for c in C: S += [{"p": soft(q[:, :2], 1), "w": .8} for q in runs(c, (c[:, 3] > 0) & inside(c, V), 8)]+[{"p": soft(q[:, :2], 1), "w": .22} for q in runs(c, (c[:, 3] == 0) & inside(c, V), 8)]
out("a07-ring-and-bar", S, V, 7)
