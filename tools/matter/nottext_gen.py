"""nottext, generator 1: CARRIED.
A small lumpy body, wound with a few bundles of thread, is carried along a path. Every little way it
is put down and drawn again: its thread has crept, its shape has been kneaded a little further, it has
turned. What is put down covers what it lands on. Slow places go dense, fast places fall apart into
single bodies. Nothing here knows about letters, bones or animals.

    generate(seed, **params) -> (strokes, size)
    python tools/matter/nottext_gen.py --seed 1 --count 12 --set path=page
"""
from nottext_gen_lib import *
PARAMS = {
 "path": dict(default="any", choices=["any", "columns", "lines", "page", "one", "wander", "crossing", "rings", "to_and_fro", "still"], text="Where the bodies are carried: standing columns, written lines, a full page, one large passage, a wandering track, tracks that cross, rings, back and forth over the same ground, or not at all."),
 "bodies": dict(default=5, min=1, max=16, int=True, text="How many separate bodies are carried (ignored where the path needs only one)."),
 "size": dict(default=1., min=.4, max=2.2, text="How big the body is next to its path: small bodies write, large ones become a single thing."),
 "pace": dict(default=.17, min=.05, max=.8, text="How far it goes between two drawings, in body widths: small gives solid trunks, large gives separate stamps."),
 "rhythm": dict(default=1.1, min=0, max=2.5, text="How unevenly it travels: 0 is a steady march, high dwells in one place and leaps across another."),
 "knead": dict(default=.2, min=0, max=.45, text="How much the body is deformed on the way: 0 stays a stiff made thing, high turns soft and organic."),
 "turn": dict(default=.03, min=0, max=.5, text="How much it turns between drawings: 0 slides, high screws."),
 "bundles": dict(default=3, min=1, max=7, int=True, text="How many bundles of thread are wound on it: few leaves pieces of body unseen, many closes it up."),
 "thread": dict(default=.62, min=.3, max=1.4, text="Distance between neighbouring threads in mm: fine goes dark, coarse stays open."),
 "hand": dict(default=.3, min=0, max=1, text="How often a finger runs round the body and leaves its loose outline."),
 "cover": dict(default=.85, min=0, max=1, text="How often a drawing hides what is under it: 0 is an x-ray of every state at once, 1 is a solid shell."),
 "vary": dict(default=.55, min=0, max=1, text="How far each seed wanders from the values above (values you set yourself are kept)."),
}
def carry(sheet, r, p, path, size, n):
    """path(u), size(u) for u in 0..1; n drawings"""
    P = built(r, [part(r) for _ in range(4)], int(r.integers(2, 5))); n = max(2, int(n)); s0 = size(.5); d = p["thread"]/s0; grid = int(np.clip(s0*7, 70, 300))
    sn = knead(P, r, n, gap=.07, deep=p["knead"]*1.4, wide=.2, fav=3)[1] if p["knead"] > .015 else None
    B = bundles(r, p["bundles"], d)
    for b in B: b["m"] = max(3, int(b["m"]*(.055/d)**.6))
    speed = np.exp(p["rhythm"]*gf1(r.normal(0, 1, n)*4, max(2, n/18))); u = np.cumsum(speed); u = (u-u[0])/(u[-1]-u[0]+1e-9); th = r.uniform(0, 6.3); w = 0; way = r.choice([-1, 1]); full = [.0, .5, 1.][r.integers(3)]
    for i in range(n):
        Q = P if sn is None or i < 2 else norm(Polygon(sn[i])); w = w*.9+r.normal(0, .025); th += w+way*p["turn"]; s = size(u[i]); at = path(u[i]); L = windc(Q, B, r, grid, round_=.2+.4*min(1, p["knead"]*4))
        if r.random() < p["hand"]: L += smooth(handled(Q, r, int(r.integers(1, 5)))[0], .03)
        L = place(L, *at, s, th); G = None
        if r.random() < p["cover"]: G = hull_of(L, .3).union(af.translate(af.rotate(af.scale(Q, s*.97, s*.97, origin=(0, 0)), th, origin=(0, 0), use_radians=True), *at))
        sheet.lay(L, G); drift(B)
def generate(seed, **params):
    r = np.random.default_rng(seed); p = settle(PARAMS, r, params); sh = Sheet(); u_ = r.uniform; k = p["path"]; m = p["bodies"]; land = (300, 218); tall = (218, 300); size = land; z = p["size"]
    steps = lambda length, s, cap: int(np.clip(length/(2*s*p["pace"]), 3, cap))
    def straight(a, b, s, cap, sway=.0):
        a, b = np.array(a, float), np.array(b, float); D = np.hypot(*(b-a))+1e-9; nn = np.array([-(b-a)[1], (b-a)[0]])/D; f = u_(1, 5); g = u_(0, 6); carry(sh, r, p, lambda u: a+(b-a)*u+nn*sway*s*math.sin(f*u+g), lambda u: s, steps(D, s, cap))
    if k in ("columns", "lines"):
        size = tall if k == "columns" else land; A, C = (size[1], size[0]) if k == "columns" else size; s = min(17*z, C/(2.4*m)+3); gap = min(2.6*s, (C-24)/m); o = (C-gap*(m-1))/2
        for j in range(m):
            e = u_(.45, .97)*(A-2*s-24); st = 12+s+(0 if r.random() < .7 else u_(0, A-2*s-24-e)); c = o+j*gap; a, b = (c, st), (c, st+e)
            if k == "lines": a, b = a[::-1], b[::-1]
            straight(a, b, s, 90, .15)
    elif k == "page":
        size = tall if r.random() < .7 else land; s0 = 6.4*min(1.7, max(.7, z)); x = 12+s0; up = r.random() < .5; A, C = (size[1], size[0]) if up else size
        while x < C-10-s0:
            y = 12+r.exponential(7); s = s0*u_(.85, 1.15)
            while y < A-34:
                l = min(r.choice([u_(.5, 2.2)*s, u_(4, 14)*s]), A-14-2*s-y)
                if l < 1: break
                a, b = (x, y+s), (x, y+s+l); straight(*((a, b) if up else (a[::-1], b[::-1])), s, 60); y += l+2*s+u_(2, 5)+(r.exponential(18) if r.random() < .15 else 0)
            x += 2.55*s0
    elif k == "one":
        size = [tall, land, (218, 218)][r.integers(3)]; s = 44*z**.7; A = np.array(size, float); ax = int(size[1] > size[0]) if size[0] != size[1] else int(r.integers(2)); a, b = A/2, A/2; a = a.copy(); b = b.copy(); half = max(10, A[ax]/2-s-8); a[ax] -= half; b[ax] += half; straight(a, b, s, 70, .2)
    elif k == "wander":
        K = r.uniform([40, 36], [260, 182], (int(r.integers(5, 9)), 2)); c = CubicSpline(np.linspace(0, 1, len(K)), K); D = np.hypot(*np.diff(c(np.linspace(0, 1, 200)), axis=0).T).sum(); s = 18*z; sw = r.random() < .6; q = u_(0, 6); carry(sh, r, p, c, (lambda u: s*(.3+.7*math.sin(q+u*4)**2)) if sw else (lambda u: s), steps(D, s, 200))
    elif k == "crossing":
        for j in range(max(2, min(m, 7))): t = u_(0, math.pi); c = np.array([150, 109])+r.normal(0, 22, 2); v = np.array([math.cos(t), math.sin(t)])*u_(70, 125); straight(c-v, c+v, 17*z*u_(.6, 1.3), 80, .1)
    elif k == "rings":
        put = []
        for _ in range(300):
            R = u_(16, 46)*min(1.5, z**.5); s = R*u_(.4, .85); c = r.uniform([R+s+6]*2, [max(R+s+7, 294-R-s), max(R+s+7, 212-R-s)])
            if len(put) < min(m, 7) and all(np.hypot(*(c-q))+0 > (R+s+w)*.86 for q, w in put): put.append((c, R+s)); t = u_(0, 6); w = r.choice([-1, 1]); arc = u_(.65, 1.); carry(sh, r, p, lambda u: c+R*np.array([math.cos(t+w*6.283*arc*u), math.sin(t+w*6.283*arc*u)]), lambda u: s, steps(6.283*R*arc, s, 90))
    elif k == "to_and_fro":
        s = 21*z; f = u_(1.5, 4.5); h = u_(60, 105); t = u_(20, 60); carry(sh, r, p, lambda u: (150+h*math.sin(6.283*f*u), 109-t+2*t*u), lambda u: s, steps(4*h*f, s, 200))
    else:
        size = (218, 218); s = 82*min(1.15, z**.4); e = u_(.4, 1.); carry(sh, r, p, lambda u: (109, 109), lambda u: s*(1+(e-1)*u), int(np.clip(4/p["pace"], 5, 48)))
    return fit(sh.strokes(.45), size), size
if __name__ == "__main__": cli(PARAMS, generate, "gen")
