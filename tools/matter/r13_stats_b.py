"Counting and carrying: sheets b.."
from r13_stats_lib import *
def _said(n, size, cap=6, m=16, tol=.8, k=1.6, c=RED):
    l, (W, H) = lines_of(n); a, b = first_said(l, m=m, tol=tol); cnt = np.zeros(1 << 16, int); S = pen(a, INK, .5)
    for i, q in b:
        cnt[i] += 1
        if cnt[i] <= cap: S.append(dict(p=q, w=.3, c=c))
    print(n, "kept", len(a), "carried", len(b), "places", (cnt > 0).sum(), "busiest", cnt.max()); f = min(size[0] / W, size[1] / H)
    return [{**s, "p": s["p"] * f + [(size[0] - W * f) / 2, (size[1] - H * f) / 2]} for s in S], size
def b01_first_said(): "A knitted sheet where every passage that had been made before is carried back to the place where it was first made."; return _said("fill/fill_silt_gen-s112", (400, 400))
def b02_first_said_rope(): "The same with a rope."; return _said("errand/p09-back-1", (420, 300), m=20, tol=1.)
def b03_first_said_rows(): "The same with rows of one sign."; return _said("context/f-r-swap-g", (420, 300), m=14, tol=1.2)
def b04_sorted_inside():
    "An old drawing cut at its crossings. Every piece keeps its two ends, its length and its turns, but makes the turns in order, most left first."
    l, (W, H) = lines_of("liquid/b-melt"); S = []; k = 2.4
    for p in pieces(l):
        p = p * k; q = sorted_inside(p) if len(p) > 3 else p
        S.append(dict(p=q if q is not None else p, w=.4 if q is not None else .8, c=INK if q is not None else RED))
    return S, (W * k, H * k)
def b05_half_turned():
    "One mark, chained into rows. In some places the same mark is turned half round. The echo of the turned mark is the same as that of the unturned, and nothing was moved."
    g = A([[0, 0], [.06, -.95], [.3, -1.15], [.34, -.8], [.16, -.62], [.3, -.2], [.62, -.08], [.85, -.16], [1, 0]]); g = smooth_(g); f = A([1, 0]) - g[::-1]; W, H = 700, 500; o = old("errand/p17-cross-3", (40, 30, 620, 440)); w = Wire(o, 2.)
    fig = lambda q: w.near(q)[0] < 5
    out = []
    for y in np.arange(16, H - 6, 6.):
        xs = np.arange(8, W - 14, 8.); m = fig(np.c_[xs + 4, np.full(len(xs), y - 1)]); out.append(res(np.vstack([(f if a else g) * [8, 9] + [x, y] for x, a in zip(xs, m)]), .4))
    return pen(out, INK, .5), (W, H)
def smooth_(g): from scipy.interpolate import make_interp_spline; t = np.r_[0, np.cumsum(np.hypot(*np.diff(g, axis=0).T))]; return make_interp_spline(t, g, 3)(np.linspace(0, t[-1], 40))
def b06_the_450th_time():
    "A drawing of a rope. A passage that had been made before goes back to where it was first made, but every further time lies a little beside the last one. The counts become bodies."
    return _stack("errand/p09-back-1", (700, 500), 20, 1., .62)
def b07_rows_by_count(): "The same with rows of one sign, broken here and there."; return _stack("context/f-r-swap-g", (700, 500), 14, 1.2, .9)
def _stack(n, size, m, tol, gap):
    l, (W, H) = lines_of(n); a, b = first_said(l, m=m, tol=tol); cnt = np.zeros(1 << 16, int); f = min(size[0] / W, size[1] / H); off = [(size[0] - W * f) / 2, (size[1] - H * f) / 2]; S = [dict(p=p * f + off, w=.7, c=INK) for p in a]
    for i, q in b:
        cnt[i] += 1; q = res(q * f + off, 1.); c = q[-1] - q[0]; v = A([-c[1], c[0]]) / max(1e-6, np.hypot(*c)); mid = q.mean(0); v = v if v @ (A(size) / 2 - mid) > 0 else -v
        q = q + v * gap * cnt[i]; ok = (q > 4).all(1) & (q[:, 0] < size[0] - 4) & (q[:, 1] < size[1] - 4)
        if ok.all(): S.append(dict(p=q, w=.3, c=[RED, BLUE, INK, GREEN][int(i) % 4]))
    return S, size
if __name__ == "__main__": run(globals())
