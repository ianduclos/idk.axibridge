"""Probe b, question 1: calm rows drawn as one walk; the robot believes that two far apart spots are the same.
o: only the walk itself holds (a chain). c: the rows also know their neighbours (true recognitions), and hold like cloth. r: the same, but recognitions may be thrown away when they disagree."""
from r15_press_pose import *
def one(near=0, kernel=None, pitch=4., step=3., a=(190, 120), b=(420, 300), box=(14, 14, 580, 406), rounds=15, stiff=None, **k):
    W = Walk([rows(pitch, box)], step)
    if near: W.near(near)
    if stiff: W.stiff(*stiff)
    W.belief(W.at(*a), W.at(*b), **k); t = time.time(); W.pins = [0]; W.solve(kernel, anneal=20 if kernel else None, rounds=rounds); print(round(time.time() - t, 1), "s", W.X.min(0).round()[:2], W.X.max(0).round()[:2]); return W
IN = (110, 95, 484, 325); AB = dict(a=(230, 160), b=(380, 265))
JOBS = dict(o1=dict(), o5=dict(rounds=60), o6=dict(box=IN, pitch=3., step=2.5, **AB), c1=dict(near=4.6), r1=dict(near=4.6, kernel=2., rounds=20), r2=dict(near=4.6, kernel=.6, rounds=20))
if __name__ == "__main__":
    for t in sys.argv[1:]: W = one(**JOBS[t]); look("b1-" + t, crop(W.draw(.4), (9, 9, 576, 402)), T)
