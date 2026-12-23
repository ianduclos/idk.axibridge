"""Can the thin-shape finish go on any outline? Three rough outlines as somebody might draw them, e11's, e12's and e13's settings on them.
python r22_lead_own.py e11|e12|e13"""
import sys, time
from r22_cover_1 import *
import shapely.affinity as af
r = np.random.default_rng(5); t = np.linspace(0, 2 * np.pi, 400, endpoint=False)
R = 105 + sum(a * np.cos(k * t + p) for k, a, p in ((1, 18, .4), (2, 26, 1.1), (3, 14, 2.), (5, 7, .3), (9, 3, 1.), (17, 1.2, 0)))
blob = shapely.Polygon(np.c_[165 + R * np.cos(t), 165 + .85 * R * np.sin(t)]).buffer(0).difference(shapely.Point(195, 150).buffer(30))
q = np.linspace(0, 2 * np.pi, 15)[:-1]; spike = shapely.Polygon(np.c_[455 + np.where(np.arange(14) % 2, 38, r.uniform(75, 120, 14)) * np.cos(q), 120 + np.where(np.arange(14) % 2, 34, r.uniform(60, 100, 14)) * np.sin(q)]).buffer(0)
s = np.linspace(0, 1, 200); hook = shapely.LineString(np.c_[90 + 420 * s, 360 - 120 * np.sin(2.6 * s) * s + 30 * np.sin(9 * s)]).buffer(17, cap_style="flat")
hook = hook.difference(unary_union([blob, spike]).buffer(6))
SET = {"e11": (("#DCD8D2", "#B3AED6", "#CF8A2E", "#1C3640"), dict(fast=np.pi, lean=-.75, uneven=.4, deep=58., sd=8, at=(.46, .32, .13))), "e12": (("#DAD8CE", "#9DB9DB", "#B95F30", "#26282E"), dict(fast=-np.pi / 2, lean=.75, uneven=.35, deep=30., sd=15, calm=.6)), "e13": (("#DCD9CC", "#D3B553", "#A8466A", "#25305C"), dict(fast=0., lean=.6, uneven=.5, deep=40., sd=23))}
if __name__ == "__main__":
    n = sys.argv[1]; ink, kw = SET[n]; t0 = time.time(); S, z = grown((594, 420), [blob, spike, hook], ink, **kw); dt = time.time() - t0
    f = L18.look("own-" + n, S, "r22-lead", z); print(n, f, len(S), "strokes", round(dt, 1), "s to compute"); L18.look("own-" + n + "-crop", S, "r22-lead", z, box=(60, 60, 150, 110))
    out = unary_union([blob, spike, hook]).buffer(.6); bad = sum(not out.contains(shapely.LineString(k["p"])) for k in S if len(k["p"]) > 1); print("strokes leaving the shapes by more than .6 mm:", bad)
