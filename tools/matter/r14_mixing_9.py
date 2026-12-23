"""Q9: rich by number of inks, not by depth. Eight pale pens put down broad strokes until no spot takes another: the paper's limit fills the sheet and decides who breaks up."""
from r14_mixing_lib import *
def full(cap=3, n=300, seed=6):
    r = np.random.default_rng(seed); f = field(scale=260, seed=9); inks = ["y150", "o200", "m200", "c200", "b200", "p300", "g200", "r300"]; D = []; hue = field(scale=200, seed=31)
    for k in range(n):
        x, y = r.uniform(30, 564), r.uniform(30, 390); L = r.uniform(70, 190); m = 60; t = np.zeros((m, 2)); q = A([x, y]); turn = r.normal(0, .012)
        a = float(at(f, [q])[0]) * 1.1 + (np.pi / 2 if r.random() < .3 else 0) + r.normal(0, .15)
        for j in range(m): t[j] = q; q = q + L / m * A([np.cos(a), np.sin(a)]); a += turn * L / m * .6
        t -= t.mean(0) - [x, y]; t = smooth(t[::8], False); g = np.gradient(t, axis=0); g /= np.hypot(*g.T)[:, None]; N = np.c_[-g[:, 1], g[:, 0]]
        c = inks[int((float(at(hue, [[x, y]])[0]) * 1.1 + r.normal(0, 1.1) + 20) % 8)]; w = int(r.integers(4, 9))
        for i in range(w):
            e = r.integers(0, 14, 2); z = (t + N * (i - w / 2) * 5.3)[e[0]:len(t) - e[1]]; D += pen(cut([z], None, edge=20), c, 5.)
    order = sorted(D, key=lambda s: -RP.rgb(s["c"]).sum()); return spare(D, cap, k=.12, short=1., order=order)
if __name__ == "__main__": keep("a07-until-the-paper-is-full", full(), "Eight pale pens, 300 broad strokes, light ones first. No spot takes more than three passes, so whoever comes late breaks into dashes and dots.", boxes=[(220, 130, 140, 100)])
