from r13_eye_crowd import *
from r13_eye_b import st, inside
from skimage.measure import find_contours
def film(name, size, levels=(.35, .65), sig=2.2, least=60, crop=8):
    "Borders between light and dark in a film frame, as strokes. Only a source of line."
    a = np.array(Image.open(ROOT / ".local/matter/film" / f"{name}.png").convert("L"), float); m = a.shape[0] // crop // 4; a = a[m:-m, m * 2:-m * 2]; a = nd.gaussian_filter(a, sig); a = (a - np.percentile(a, 2)) / np.ptp(np.percentile(a, [2, 98])); k = max(size[0] / a.shape[1], size[1] / a.shape[0]); return [c[:, ::-1] * k for l in levels for c in find_contours(a, l) if len(c) * k > least]
def d01():
    "Two people look at the same drawing, one at its left end and one at its right."
    S = (720., 460.); s0 = hand("trail_slime", 5, 6., (40, 40, 640, 380)) + hand("lichtenberg", 5, 6., (120, 60, 500, 340)); g1, g2 = (150., 250.), (590., 170.)
    a, b = crowded(s0, g1, seed=1), crowded(s0, g2, seed=2); 
    for q, g in ((a, g1), (b, g2)): x, y = stats([res(p, .5) for p in s0], S, g), stats(q, S, g); print("patch statistics r", round(np.corrcoef(x[0], y[0])[0, 1], 3), "places r", round(np.corrcoef(x[1], y[1])[0, 1], 3), len(q))
    return st(a, 1., INK) + st(b, 1., RED), S
def d02():
    "water"
    S = (720., 480.); s0 = film("h2o-0318s", S); g = (250., 230.); a = crowded(s0, g, clear=45., seed=1); return st(inside(a, S), .5, INK), S
if __name__ == "__main__":
    for n in sys.argv[1:]: t = time.time(); s, size = globals()[n](); quick(n, s, size); print(n, len(s), ink_time(s), round(time.time() - t), "s", flush=True)
