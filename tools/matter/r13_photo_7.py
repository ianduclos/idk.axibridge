"""r13 photo, 7: collisions."""
from r13_photo_lib import *
from r13_photo_2 import share, key, bits, cells
from r13_photo_6 import film, floor_path, rake
def river(y):
    "How much each place looks like the river and its sand: light and not green."
    a = photo(f"eo-84833-{y}", rgb=True); v = a[..., 0] * 1.3 - a[..., 1] * .75 + a[..., 2] * .2; v = nd.gaussian_filter(v, 1.5) - nd.gaussian_filter(v, 45); return np.clip((v - np.percentile(v, 80)) / (np.percentile(v, 99.3) - np.percentile(v, 80)), 0, 1)
def n17_same_river_twice():
    "The same river photographed in 1985 and in 2014. Two crews of the same size have to get down the sheet by it, one for each year."
    W, H = 480., 720.; o = []
    for y, c in ((1985, INK), (2014, RED)): o += ink(flip(spare(traffic(lay(river(y) ** 2.5, W, H).T, 110, floor=.3, slow=3.), .4, 1.3)), .4, c)
    return full(o, (W, H), 3.), (W, H)
def trodden(photo_, box, W, H, p, c, seed, colours, w, r_=12., grip=.7, who=("a", "b"), part=(0, 1)):
    "A shared photograph on the floor, one pen under each performer."
    r = np.random.default_rng(seed); R, N = int((H - 16) / p), int((W - 16) / c); m = 1 - cells(photo(photo_, box), R, N); k = key(R, N, r, .45); b = bits(m, r); o = []
    for f, s, col in zip(who, (k, k ^ b), colours):
        at = film(f)[2]; at = at[int(part[0] * len(at)):int(part[1] * len(at))]; q, L = rake(share(s, c, p, p / 2, (8, 8)), floor_path(at, W, H), r=r_, grip=grip, step=.8); print(f, round(L / 1000, 1), "m walked"); o += ink(q, w, col)
    return o
def n16_walked_over_by_two():
    "A photograph split into two sheets of chance. One performer walks for forty minutes over the first, another over the second. It survives where nobody went, or where both went the same way."
    W, H = 760., 520.; return full(trodden("bc-16", (0, .25, 1, .86), W, H, 2.4, 2.4, 16, (RED, BLUE), .9), (W, H), 3.2), (W, H)
def n21_walked_over_paper_has_a_say():
    "n16 again, but the paper refuses more than about four layers: where both performers trod most, the photograph wears through to white."
    W, H = 760., 520.; return full(trodden("bc-16", (0, .25, 1, .86), W, H, 2.4, 2.4, 16, (RED, BLUE), .9), (W, H), 2.2), (W, H)
if __name__ == "__main__": run(globals())
