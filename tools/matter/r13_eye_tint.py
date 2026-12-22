"""Colour that no pen drew. A dark line with a thin coloured line touching it on one side tints the whole white area on that side (Pinna 1987; strokes of 6 arcmin,
which is 0.7 mm at 40 cm). Model after Grossberg: colour leaks out of the fringe and spreads through white paper; dark lines are walls; spreading fades slowly.
fringe() lays the thin lines, tint() predicts what is seen, flux() is a check."""
from r13_eye_lens import *
def offset(p, a):
    t = np.gradient(p, axis=0); t /= np.maximum(1e-9, np.hypot(*t.T))[:, None]; return p + np.c_[-t[:, 1], t[:, 0]] * np.reshape(a, (-1, 1))
def fringe(strokes, colour, gap=.75, w=.7, least=4.):
    """colour(xy) -> index into pens or -1, asked on each side of every line separately. Returns {index: [lines]}. Pieces that would run over another line are left out."""
    t = cKDTree(np.vstack([res(p, .5) for p in strokes])); o = {}
    for p in strokes:
        p = res(p, .5); p = np.c_[nd.gaussian_filter1d(p[:, 0], 1.5), nd.gaussian_filter1d(p[:, 1], 1.5)]
        for s in (1, -1):
            q = offset(p, s * gap); far = offset(p, s * 4.); k = np.where(t.query(q)[0] < gap * .8, -1, colour(far)); e = np.r_[0, np.flatnonzero(np.diff(k)) + 1, len(k)]
            for a, b in zip(e[:-1], e[1:]):
                if k[a] >= 0 and (b - a) * .5 > least: o.setdefault(int(k[a]), []).append(q[a:b])
    return o
def tint(dark, strokes, size, px=1.5, steps=4000, fade=2e-4):
    "Seen colour of the paper: chroma of the thin lines, spread by diffusion that cannot cross the dark lines."
    from r13_eye_hide import cover
    wall = cover(dark, size, px)[..., 1]; src = cover(strokes, size, px); src = src - src.min(-1, keepdims=True); w = np.exp(-wall * 14); a, b = np.minimum(w[1:], w[:-1])[..., None] * .24, np.minimum(w[:, 1:], w[:, :-1])[..., None] * .24; c = src.copy()
    for _ in range(steps):
        d = np.zeros_like(c); f = a * (c[1:] - c[:-1]); d[:-1] += f; d[1:] -= f; f = b * (c[:, 1:] - c[:, :-1]); d[:, :-1] += f; d[:, 1:] -= f; c = c + d + src * 4e-3 - fade * 5 * c
    return c
