from r13_open_d import *
from skimage import measure, morphology
from scipy.optimize import linear_sum_assignment
def frame_of(name, W, H, blur=5., cut=.03):
    a = np.asarray(Image.open(ROOT / f".local/matter/film/{name}.png").convert("L"), float) / 255; h, w = a.shape; m = int(cut * w); a = a[m:h - m, m:w - m]; h, w = a.shape
    r = W / H; w2, h2 = (w, int(w / r)) if w / h < r else (int(h * r), h); a = a[(h - h2) // 2:(h + h2) // 2, (w - w2) // 2:(w + w2) // 2]; a = nd.gaussian_filter(a, blur); a = nd.zoom(a, 600 / max(a.shape), order=1); r = a.ravel().argsort().argsort().reshape(a.shape) / a.size; return .5 * r + .5 * (a - a.min()) / np.ptp(a)
def lights(a, W, H, h, m=14, gap=16, most=80):
    "Pegs where the picture is locally brightest or darkest and stands out by at least h."
    o = []
    for s in (1, -1):
        l = measure.label(morphology.h_maxima(s * a, h)); o += [(x[0], x[1], s) for x in (A(q.centroid) for q in measure.regionprops(l))]
    o = A([((x + .5) / a.shape[1] * W, (y + .5) / a.shape[0] * H, s) for y, x, s in o]); o = o[(o[:, 0] > m) & (o[:, 0] < W - m) & (o[:, 1] > m) & (o[:, 1] < H - m)]; keep_ = []
    for q in o:
        if all(np.hypot(*(q - k)[:2]) > gap for k in keep_): keep_.append(q)
    return A(keep_)[:most]
def levels(P, a, W, H, n):
    b = np.pad(a, 1, mode="edge"); made = []
    for v in np.linspace(0, 1, n + 2)[1:-1]:
        for c in measure.find_contours(a, v + 1e-4):
            c = np.c_[c[:, 1] / (a.shape[1] - 1) * W, c[:, 0] / (a.shape[0] - 1) * (H + 2) - 1]
            if len(c) > 6: k = P.k; take_in(P, [c]); made.append((k, v))
    return made
def sound(P): return sum(1 for t in P.tris() for x in [[sum(P.w[key(t[i], t[(i + 1) % 3])]) for i in range(3)]] if sum(x) % 2 or 2 * max(x) > sum(x))
def e1(name="h2o-0543s", tag="e1", W=900, H=640, n=26, h=.09, pitch=1.6, cols=(INK, INK, BLUE, ORANGE)):
    a = frame_of(name, W, H); g = lights(a, W, H, h); P = Pegs(g[:, :2], (0, -1, W, H + 1)); made = levels(P, a, W, H, n); print(tag, "pegs", P.n, "level lines", P.k, "strands", P.total(), "unsound", sound(P), flush=True)
    L = lay(P, pitch, 2.5, ends="free"); v = dict(made); S = [dict(p=soften(z), w=.5, c=cols[int(v.get(k, 0) * len(cols))]) for k, z in L]; print(P.info, crossings(L), "unnamed", sum(k < 0 for k, _ in L), passes(S, (W, H)), ink_time(S)); look(tag, S, (W, H)); return S, (W, H)
def e2(): return e1("h2o-0628s", "e2")
def e3(): return e1("raison-0037s", "e3")
def e4(one="h2o-0543s", two="raison-0120s", tag="e4", W=900, H=640, n=12, most=9000):
    "a cut: the light of the first shot, its pegs walked to the lights of the second"
    a, b = frame_of(one, W, H), frame_of(two, W, H); g, f = lights(a, W, H, .07), lights(b, W, H, .05); m = min(len(g), len(f)); d = np.hypot(*(g[:, None, :2] - f[None, :, :2]).transpose(2, 0, 1)) + 300 * (g[:, None, 2] != f[None, :, 2]); i, j = linear_sum_assignment(d); g = g[i]; f = f[j]
    P = Pegs(g[:, :2], (0, -1, W, H + 1)); made = levels(P, a, W, H, n); t0 = P.total(); st = stir(P, [g[:, :2] + (f[:, :2] - g[:, :2]) * t for t in np.linspace(0, 1, 13)[1:]], most); print(tag, "pegs", P.n, "strands", t0, "->", P.total(), "step", st, "of 12")
    L = lay(P, 1.5, 2., ends="free"); v = dict(made); cols = (INK, INK, BLUE, ORANGE); S = [dict(p=soften(z), w=.5, c=cols[int(v.get(k, 0) * 4)]) for k, z in L]; print(P.info, crossings(L), passes(S, (W, H)), ink_time(S)); look(tag, S, (W, H)); return S, (W, H)
def pair(g, f, W, H):
    d = np.hypot(*(g[:, None, :2] - f[None, :, :2]).transpose(2, 0, 1)) + 120 * (g[:, None, 2] != f[None, :, 2]); i, j = linear_sum_assignment(d); return i, j
def reel(names, W, H, n, most, tag, h=.07, pitch=1.4, w=.4, cols=(INK, INK, BLUE, ORANGE), pegs=36, r0=2., sub=10):
    "The light of the first shot, carried on through the others: its pegs walk from the lights of one shot to the lights of the next."
    a = frame_of(names[0], W, H); g = lights(a, W, H, h)[:pegs]; P = Pegs(g[:, :2], (0, -1, W, H + 1)); v = dict(levels(P, a, W, H, n)); steps = []; at = g[:, :2]; kind = g[:, 2]; r = np.random.default_rng(1)
    for x in names[1:]:
        f = lights(frame_of(x, W, H), W, H, .02, gap=10, most=400); i, j = pair(np.c_[at, kind], f, W, H); z = at.copy(); z[i] = f[j, :2] + r.normal(0, .3, (len(i), 2)); z = np.clip(z, 12, [W - 12, H - 12]); steps += [at + (z - at) * t for t in np.linspace(0, 1, sub + 1)[1:]]; at = z
    t0 = P.total(); st = stir(P, steps, most); print(tag, "pegs", P.n, "strands", t0, "->", P.total(), "shots", st / sub, "of", len(names) - 1, "unsound", sound(P), flush=True)
    L = lay(P, pitch, r0, ends="free"); S = [dict(p=soften(z), w=w, c=cols[int(v.get(k, 0) * len(cols))]) for k, z in L]; print(P.info, crossings(L), passes(S, (W, H)), ink_time(S), flush=True); look(tag, S, (W, H)); return S, (W, H)
F = [f"h2o-{t:04d}s" for t in (543, 572, 600, 628, 656, 685, 92, 120, 148, 177, 205, 233, 261, 289, 318, 346, 374, 402, 431, 459, 515)]
def e5(): return reel(F, 900, 640, 12, 9000, "e5")
def e6(): return reel(["raison-0037s", "raison-0055s", "raison-0072s", "raison-0102s", "raison-0108s", "raison-0114s", "raison-0120s", "raison-0025s", "raison-0031s"], 900, 640, 14, 9000, "e6", pegs=48, cols=(INK, RED, YELLOW, INK))
def s7(): put("n07-water-in-twenty-one-shots", *reel(F, 900, 640, 12, 9000, "e5", pitch=1.5, w=.6), "The brightness lines of one frame of H2O (Steiner, 1929) are taken in as loops, and their lights then walk to the lights of the next twenty shots.")
def s8(): put("n08-springs-to-nails", *reel(["raison-0037s", "raison-0055s", "raison-0072s", "raison-0102s", "raison-0108s", "raison-0114s", "raison-0120s", "raison-0025s", "raison-0031s"], 900, 640, 14, 9000, "e6", pegs=48, cols=(INK, RED, YELLOW, INK), pitch=2., w=.9), "One frame of Le Retour a la raison (Man Ray, 1923) pulled tight round its bright and dark spots and walked through eight others; it became a machine of reels and belts.")
if __name__ == "__main__":
    for a in sys.argv[1:]: globals()[a]()
