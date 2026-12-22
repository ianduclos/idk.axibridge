"""Q8, second image: no filling-in. The last two and a half minutes, hulls at true size. A ship that was there is drawn every ten
seconds by its recorder; a ship that was only sworn to is drawn once per oath, and joined to the bridge that swore by its sight line."""
import sys; sys.path.insert(0, "tools/matter")
from r4_free_q08 import *
def hull(L, B):   # feet -> nautical miles; bow at +x; plan of a liner: long parallel sides, fine bow, round stern
    x = np.linspace(-1, 1, 60); y = np.where(x > .15, 1-((x-.15)/.85)**2.1, np.where(x < -.6, np.sqrt(np.clip(1-((x+.6)/.4)**2, 0, 1)), 1.))
    return np.vstack([np.c_[x*L/2, y*B/2], np.c_[x[::-1]*L/2, -y[::-1]*B/2]])/6076.
HD, HS = hull(697, 90), hull(525, 69)
def put(h, p, deg):
    a = np.radians(deg); f = np.array([np.sin(a), -np.cos(a)]); s = np.array([-f[1], f[0]]); q = h[:, :1]*f+h[:, 1:]*s+p; return np.vstack([q, q[:1]])
if __name__ == "__main__":
    k = 520.; st = []; M = lambda p: np.asarray(p)*k
    ha, hb = (lambda t: np.interp(t, T, HA)), (lambda t: np.interp(t, T, HB))
    # the recorder's pivot is taken as midships; the blow: Stockholm's bow in Doria's side, so set the hulls to touch at t=0
    tb = at(B, 0)+0; bow = 262.5/6076
    f = np.radians(hb(0)); shift = -(bow+42/6076)*np.array([np.sin(f), -np.cos(f)])
    for t in np.arange(-150, 1, 10.):
        st.append({"p": M(put(HD, at(A, t), ha(t))), "w": .45}); st.append({"p": M(put(HS, at(B, t)+shift, hb(t))), "w": .45})
    for t, d, b in [(when(1.5), 1.5, 32.5), (when(1.1), 1.1, 22.5), (when(1.0), 1.0, 37.5)]:
        _, p = told(A, HA, [(t, d, b)])[0]; st += [{"p": M(put(HS, p, hb(t))), "w": .45}, {"p": M([at(A, t), p]), "w": .3}]
    for t, d, b in [(-120, 1.85, -20)]:
        _, p = told(B, HB, [(t, d, b)])[0]; st += [{"p": M(put(HD, p, ha(t))), "w": .45}, {"p": M([at(B, t)+shift, p]), "w": .3}]
    al = np.vstack([s["p"] for s in st]); lo = al.min(0)-[45, 60]; sz = np.ptp(al, axis=0)+[90, 260]
    for s in st: s["p"] = s["p"]-lo
    save("r4-free", "q08-only-what-was-sworn", st, size=tuple(sz), px=3200, params={"mm_per_nautical_mile": k})
