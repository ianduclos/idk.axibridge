"""Q10: the words agree, the feet do not. Port is cut in Amsterdam feet (283.1 mm), starboard in Swedish feet (296.9 mm), as the
rulers found in the Vasa (1628). Same numbers read out on both sides, planks joined at every frame: the hull must bend.
Then the next ship is copied from the last by the same two crews. Nobody ever makes a mistake."""
import sys; sys.path.insert(0, "tools/matter")
import numpy as np
from ink import save, draw, ROOT
def ship(gen, L=61., B=11.7, n=44):
    r = (296.9/283.1)**gen; x = 1-(1-np.linspace(0, 1, n))**1.25   # frames closer towards the bow
    b = B/2*np.where(x < .55, .62+.38*np.sin(np.clip(x/.55, 0, 1)*np.pi/2), np.sqrt(np.clip(1-((x-.55)/.45)**2.2, 0, 1)))
    b = np.maximum(b, .12); s = L*np.diff(x); port, star = [np.array([0, -b[0]])], [np.array([0, b[0]])]
    # port keeps its lengths, starboard's are longer by r: both edges of each bay are true to their own ruler
    c, h = np.zeros(2), 0.
    for i in range(n-1):
        lp, ls = s[i], s[i]*r; w = b[i]+b[i+1]; t = -(ls-lp)/w; m = (lp+ls)/2       # turns towards the short side (port)
        h2 = h+t; mid = h+t/2; c = c+m*np.array([np.cos(mid), np.sin(mid)]); h = h2
        nrm = np.array([-np.sin(h), np.cos(h)]); port.append(c-nrm*b[i+1]); star.append(c+nrm*b[i+1])
    return np.array(port), np.array(star), h
if __name__ == "__main__":
    k = 11.; st = []; x0 = 0; g = 0; gens = [0, 9]
    for gen in gens:
        p, s, h = ship(gen); print(gen, "bent by", round(-np.degrees(h)), "degrees")
        st.append(np.vstack([p, s[::-1], p[:1]])*k); st += [np.array([a, b])*k for a, b in zip(p[1:-1:1], s[1:-1:1])] if gen in (gens[0], gens[-1]) else []
    al = np.vstack(st); lo = al.min(0)-[70, 60]; sz = np.ptp(al, axis=0)+[140, 160]; print(sz)
    st = [q-lo for q in st]
    if len(sys.argv) > 1: save("r4-free", sys.argv[1], st, size=tuple(sz), px=2600, pen=.45, params={"generations": gens})
    else: draw(st, tuple(sz), 1400, .5).save(ROOT/"r4-free/work/q10.jpg")
