"Pieces knitted from two dyed strands."
from r18_cover_5 import *
from scipy.interpolate import PchipInterpolator, CubicSpline
def piece(pts, wid, lean=0., sw=4.2, rh=3.1, hole=None, seed=0):
    "Rows of loops across a spine; returns rows as (curve, arc length so far). wid = (fraction, left, right)."
    r = np.random.default_rng(seed); p = A(pts, float); u = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; sx = CubicSpline(u, p); t = np.linspace(0, u[-1], 3000); q = sx(t); L_ = np.r_[0, np.cumsum(np.hypot(*np.diff(q, axis=0).T))]; w = A(wid, float); wl, wr = PchipInterpolator(w[:, 0], w[:, 1]), PchipInterpolator(w[:, 0], w[:, 2]); rows, n = [], int(L_[-1] / rh); wob = gaussian_filter1d(r.normal(0, 1, (n + 1, 400)), 3, axis=0); wob = gaussian_filter1d(wob, 3, axis=1); wob /= wob.std()
    for k in range(n):
        f = k / n; a0, a1 = -int(wl(f) / sw), int(wr(f) / sw)
        if a1 - a0 < 2: continue
        th = np.linspace(a0, a1, (a1 - a0) * 22 + 1); ph = 2 * np.pi * th; x = th * sw + .235 * sw * np.sin(2 * ph); y = -.5 * rh * 1.62 * np.cos(ph); col = np.clip(th + 200, 0, 399); y = y + .32 * map_coordinates(wob[k], [col], order=1); x = x + .3 * map_coordinates(wob[k][::-1], [col], order=1)
        if hole and k > hole[1]: g = np.exp(-((th - hole[0] - .5) / (.55 + .012 * (k - hole[1]))) ** 2); y = y * (1 - .93 * g); x = x + 3.2 * np.tanh((th - hole[0] - .5) * 1.4) * np.exp(-np.abs(th - hole[0] - .5) / 3.) * min(1, (k - hole[1]) / 14)
        s = np.interp(k * rh + y + lean * (x / 60) ** 2 * 4, L_, t); c, d = sx(s), sx(s, 1); d /= np.hypot(*d.T)[:, None]; rows.append((c + np.c_[-d[:, 1], d[:, 0]] * x[:, None])[::1 if k % 2 else -1])
    return rows
def dye(rows, seq, off, shift, soft, r):
    "Cut the yarn where its dye changes; near a change both colours are there in short bits. seq = [(pen, length)]."
    P = sum(l for _, l in seq); edges = np.cumsum([0] + [l for _, l in seq]); out = []; s0 = off
    for c in rows:
        g = np.gradient(c, axis=0); g /= np.maximum(np.hypot(*g.T), 1e-6)[:, None]; c = c + np.c_[-g[:, 1], g[:, 0]] * shift; s = s0 + along(c); s0 = s[-1]; m = s % P + soft * np.interp(s, np.arange(s[0], s[-1] + 6, 3.), r.normal(0, 1, len(np.arange(s[0], s[-1] + 6, 3.)))); k = np.clip(np.searchsorted(edges, m % P, side="right") - 1, 0, len(seq) - 1); cut = np.flatnonzero(np.diff(k)) + 1
        for a_, b_ in zip(np.r_[0, cut], np.r_[cut, len(c)]):
            if b_ - a_ > 2: out.append((seq[k[a_]][0], c[a_:min(b_ + 1, len(c))]))
    return out
def a(size=(594, 420), PENS=(("#C9A24E", .7), ("#6F8FA8", .7), ("#7D3B4F", .7), ("#2F4A42", .7))):
    r = np.random.default_rng(3); S = []; box_ = rect(9, 9, size[0] - 9, size[1] - 9)
    K = [piece([(40, 40), (120, 120), (150, 230), (120, 330), (30, 400)], [(0, 60, 26), (.2, 74, 40), (.42, 36, 66), (.6, 26, 84), (.8, 50, 58), (1, 70, 30)], seed=1, hole=(4, 34)),
         piece([(250, -10), (300, 90), (400, 150), (520, 150), (610, 90)], [(0, 40, 40), (.22, 66, 30), (.4, 84, 40), (.62, 40, 74), (.82, 22, 60), (1, 50, 40)], seed=2),
         piece([(250, 430), (290, 350), (370, 300), (450, 310)], [(0, 40, 60), (.35, 24, 46), (.7, 40, 20), (.9, 26, 10), (1, 8, 4)], seed=3),
         piece([(600, 250), (560, 320), (500, 370), (470, 430)], [(0, 36, 20), (.4, 50, 36), (1, 30, 60)], seed=4)]
    off = 0
    for q, rows in enumerate(K):
        for j, (seq, sh) in enumerate((([(0, 520), (1, 330), (0, 240), (2, 300)], -.42), ([(1, 410), (3, 260), (2, 350), (1, 150)], .42))):
            for pen, c in dye(rows, seq, off + 700 * j + 333 * q, sh, 16., r):
                g = LineString(c).intersection(box_)
                for e in shapely.get_parts(g):
                    if e.geom_type == "LineString" and e.length > 1: S.append(dict(p=shapely.get_coordinates(e), w=PENS[pen][1], c=PENS[pen][0]))
    return S, size
if __name__ == "__main__" and "a" in sys.argv: S, z = a(); look("11a", S, z, [(130, 130), (370, 110), (300, 310)])
