"""The push again: larger, turned over, lines that simply stop (few breaks), a second pen's worth of ink only in the fold."""
from r17_free_soft import *
T = "r17-free"; SC = "/private/tmp/claude-501/s/843255232581/scratchpad/"
x = np.linspace(-160, 760, 500); y = 95 + 26 * np.sin(x / 190.) + .06 * x
g = shapely.Polygon(np.r_[np.c_[x, y], [(760, 640), (-160, 640)]])
def solve(path, wide=10., la=14, h=4., name="x"):
    B = Soft(g, h); at = A([250., np.interp(250, x, y)]); P = np.vstack([at, silk(A([at, *(at + A(path))]), 25)])
    hold = (B.R[:, 1] > 625) | (B.R[:, 0] < -150) | (B.R[:, 0] > 750); B.solve(push(B, at, P, wide, hold), steps=14, it=260, la=la); return B
def stops(B, S, rng, a, b, gone=.3):
    "Every line runs on until the strain under it falls below its own threshold, then a short stutter, then nothing."
    fe = LinearTriInterpolator(Triangulation(*B.R.T, B.T), np.log10(strain(B) + 1e-4)); out = []
    for q in S:
        p = res(q["p"], 1.)
        if len(p) < 8: continue
        v = gaussian_filter1d(np.ma.filled(fe(*p.T), -4), 5); th = rng.uniform(a, b) if rng.random() < .85 else rng.uniform(a - gone, a); on = v > th
        for r in np.split(np.arange(len(p)), np.where(np.diff(on.astype(int)))[0] + 1):
            if on[r[0]] and len(r) > 3: out.append({**q, "p": p[r]})
    return out
def place(S, turn, scale, at, to):
    c, s = np.cos(turn), np.sin(turn); M = scale * A([[c, s], [-s, c]]); return [{**q, "p": (q["p"] - at) @ M + to} for q in S]
if __name__ == "__main__":
    rng = np.random.default_rng(9)
    B = solve([(10, 110), (75, 190), (165, 175)])
    k = 1.75; S = inside(rows((-150, 40, 900, 560), .72 , .4, "#17150F", .07), g.buffer(-.3))
    S = B.carry(stops(B, S, rng, -1.15, .1))
    S = place(S, np.radians(128), k, A([300, 230]), A([330, 215])); S = crop(S, (14, 14, 566, 392))
    print(show("q03b", S, T, boxes=[(300, 150, 90, 80), (90, 60, 80, 70)]))
