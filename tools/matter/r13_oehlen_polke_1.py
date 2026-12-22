from r13_oehlen_polke_lib import *
def fm(seed, H, a, l):
    r = np.random.default_rng(seed); z = nd.gaussian_filter1d(r.normal(size=int(H) + 1), l, mode="nearest"); z = z / z.std() * a; return lambda y: np.interp(y, np.arange(len(z)), z)
def form(W, H, seed=3):
    "An office form: rules, boxes, columns. No letters."
    r = np.random.default_rng(seed); q = []; y = 40.
    while y < H - 40:
        h = r.choice([5., 5., 5., 9., 26.]); 
        q.append(A([[30, y], [W - 30, y]]))
        if h > 20:
            for x in np.r_[30, np.sort(r.uniform(60, W - 60, r.integers(2, 6))), W - 30]: q.append(A([[x, y], [x, y + h]]))
        y += h
    return q
def n01_the_form_was_moved():
    """An empty office form is copied while someone moves it on the glass: a rule that is met twice is printed twice, a rule that is missed is gone."""
    W, H = 500, 700; q = form(W, H); d1, d2, d3 = fm(4, H, 26, 16), fm(5, H, 34, 28), fm(6, H, .16, 45)
    s = copier(q, H, lambda y: (d2(y), d1(y), d3(y)), (250, 350)); return clip([dict(p=p, w=.7, c=INK) for p in s], W, H, 8), (W, H)
def a02_hand():
    """One long hand line, copied with one steady shove."""
    W, H = 600, 600; q = hand(HAND, 5, 9., (60, 60, 480, 480)); d1, d2, d3 = fm(14, H, 30, 14), fm(15, H, 24, 34), fm(16, H, .2, 60)
    s = copier(q, H, lambda y: (d2(y), d1(y), d3(y)), (300, 300)); return clip([dict(p=p, w=.8, c=INK) for p in s], W, H, 8), (W, H)
def b01_red():
    """The miscopied form is corrected in red: every line that stops must go on, as it was going, until it meets something. Then the red is corrected in blue."""
    s, (W, H) = n01_the_form_was_moved(); s, _ = correct(s, W, H, [(RED, .9), (BLUE, 1.6), (INK, 2.6)], fog=0); return s, (W, H)
def b02_fog():
    """The same corrector on a drawing of loose strokes, with a second rule: crowded places are scribbled over. The scribbles have ends, so the first rule never finishes."""
    W, H = 700, 520; s = [dict(p=p, w=.4, c=INK) for k in range(5) for p in hand("dance_thrusting", 10 + k, 2.2, (60 + 110 * k, 60 + 50 * (k % 3), 170, 260))]; s, _ = correct(s, W, H, [(RED, .8), (BLUE, 1.2), (YELLOW, 2.)], fog=16, fogs=30, crowd=3); return clip(s, W, H, 5), (W, H)
HAND = "ingres"
if __name__ == "__main__": run(globals())
