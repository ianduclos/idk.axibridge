"""Q8: one night, two bridges. Tracks from the course recorders (Halpern's published reading), nautical miles, collision at 0,0.
Each officer's sworn range and bearing puts the OTHER ship somewhere. Where were the ships that were only told about?"""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save
DT = 5.   # seconds; t = seconds before the collision, negative
T = np.arange(-1560, DT, DT)
def course(kn, pts): return np.interp(T, [p[0] for p in pts], [p[1] for p in pts]), kn
dor = course(21.8, [(-1560, 268), (-345, 268), (-325, 264), (-120, 263.5), (-30, 263), (0, 254)])
sto = course(18.5, [(-1560, 90), (-1260, 90), (-1255, 89.5), (-240, 89.5), (-210, 87), (-180, 90), (-150, 93), (-120, 93), (-60, 117), (-30, 117), (0, 129.5)])
def track(c):
    h, kn = c; h = np.radians(h); v = np.c_[np.sin(h), -np.cos(h)]*kn/3600*DT; p = np.cumsum(v, 0); return p-p[-1]
A, B = track(dor), track(sto); HA, HB = dor[0], sto[0]
at = lambda P, t: np.array([np.interp(t, T, P[:, 0]), np.interp(t, T, P[:, 1])])
rng = np.hypot(*(A-B).T); when = lambda d: T[np.argmin(abs(rng-d))]
def told(P, H, sight):
    """sightings (true range or time, told range, told relative bearing, + starboard) -> points where the other ship was said to be"""
    out = []
    for t, d, b in sight:
        h = np.radians(np.interp(t, T, H)+b); out.append((t, at(P, t)+d*np.array([np.sin(h), -np.cos(h)])))
    return out
# from Andrea Doria: officers; from Stockholm: third officer. Times by the true distance apart, except where the course change dates it.
SA = [(when(17), 17, 4), (-360, 3.5, 15), (when(1.5), 1.5, 32.5), (when(1.0), 1.0, 37.5)]
CA = [(-360, 5., 14), (when(1.1), 1.1, 22.5)]     # the captain, who later gave way to his officers
SB = [(when(12), 12, -1), (when(10), 10, -2), (when(6), 6, -4), (-120, 1.85, -20)]
if __name__ == "__main__":
    print("closest told", [round(float(np.hypot(*(p-at(B, t)))), 2) for t, p in told(A, HA, SA)], [round(float(np.hypot(*(p-at(A, t)))), 2) for t, p in told(B, HB, SB)])
    k = 175.; W, H = 900, 560; O = np.array([W*.47, H*.5]); st = []
    M = lambda p: np.asarray(p)*k+O
    def between(tl, t):   # the ship as told, at any time: range and place run straight between sworn points
        tt = [x[0] for x in tl]; q = np.array([x[1] for x in tl]); return np.array([np.interp(t, tt, q[:, 0]), np.interp(t, tt, q[:, 1])])
    TA, TB = told(A, HA, SA), told(B, HB, SB)
    for t in np.arange(-420, 0, 10.):
        if t <= TA[-1][0]+1: st.append({"p": M([at(A, t), between(TA, t)]), "w": .3})
        if t <= TB[-1][0]+1: st.append({"p": M([at(B, t), between(TB, t)]), "w": .3})
    from shapely.geometry import LineString, box
    fr = box(28, 28, W-28, H-28); out = []
    for P in (A, B): st.append({"p": M(P), "w": .9})
    for s in st:
        g = LineString(s["p"]).intersection(fr)
        for q in getattr(g, "geoms", [g]):
            if not q.is_empty: out.append({"p": np.array(q.coords), "w": s["w"]})
    save("r4-free", "q08-two-bridges-one-night", out, size=(W, H), px=3200, params={"mm_per_nautical_mile": k, "seconds_between_sights": 10})
