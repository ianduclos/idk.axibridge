"""r13 photo, 8: the particle decoder fed with things that are not particles."""
from r13_photo_lib import *
from r13_photo_4 import bubbles, window, agree, company, dual
from r13_photo_6 import film, floor_path
def n18_moments_in_line():
    "The bubble chamber's decoder fed with a dance: each second is a dot on the floor, each dot becomes all the straight walks it could have been part of. Drawn only where the seconds agree."
    p = floor_path(film("a")[2], 760, 520, 0.); p = p[np.linspace(0, len(p) - 1, 1300).astype(int)]; p = (p - p.mean(0)) / 380; W, H = 860., 560.; q = window(p, W, H, 0, np.pi, -.8, .8, 2600)
    return full(agree(q, H, 2.5, ((.3, 55, 84, BLUE, 61), (.3, 84, 95, MAGENTA, 61), (.6, 95, 100, INK, 61)), 1.6), (W, H), 2.6), (W, H)
def n19_the_answer_asked_again():
    "The places where a photograph's bubbles agreed are taken as bubbles themselves and asked the same question. What they agree on is no longer about particles."
    p, v = bubbles("bc-14", (.02, .02, .98, .98), 900); W, H = 760., 760.
    for k in range(2):
        q = window(p, 100, 100, .0, np.pi, -1, 1, 1200); c = company(q, 100, .5); Y = np.stack([a[:, 1] for a in q]); g = np.zeros((400, 400)); ii = np.clip((Y * 4).astype(int), 0, 399); jj = np.broadcast_to((np.arange(1200) / 3).astype(int), Y.shape); np.add.at(g, (ii, jj), 1); g = nd.gaussian_filter(g, 1.2) - nd.gaussian_filter(g, 8); pk = (g == nd.maximum_filter(g, 5)); y, x = np.nonzero(pk); o = np.argsort(-g[y, x])[:700]; p = np.c_[x[o] - 200, y[o] - 200] / 200.
    q = window(p, W, H, .0, np.pi, -1.1, 1.1, 2600); return full(agree(q, H, 3., ((.3, 74, 92, GREEN, 41), (.6, 92, 100, INK, 41)), 1.6), (W, H), 2.6), (W, H)
if __name__ == "__main__": run(globals())
