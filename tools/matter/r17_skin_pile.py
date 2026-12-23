"""Pile, nap, fur: tens of thousands of hairs, each rooted somewhere, leaning with its neighbours, gathered into tufts, carrying its own ink over whatever lies beyond.
    f = Field(size); f.th (direction, radians) f.len (mm) f.den (hairs per mm2) f.mess (radians) f.tuft (0..1)   maps on a 1 mm grid, change them freely
    H = grow(f, seed)                         roots and 9-point hairs
    S = ink(H, pens, share)                   pens: [(c, w)], share(x, y) -> one weight per pen; every hair picks one pen"""
from r17_skin_lib import *
from scipy.ndimage import gaussian_filter, map_coordinates, zoom
from scipy.spatial import cKDTree
def cloud(shape, mm, seed, octaves=1):
    "Smooth noise, about -1..1, features about mm wide."
    g = np.random.default_rng(seed); o = np.zeros(shape); a = 1.
    for k in range(octaves):
        s = max(.6, mm / 2.5 / 2 ** k); q = max(1, int(s / 2)); n = gaussian_filter(g.normal(size=(shape[0] // q + 6, shape[1] // q + 6)), s / q, mode="wrap"); n = zoom(n, q, order=1)[:shape[0], :shape[1]] if q > 1 else n[:shape[0], :shape[1]]; o += a * n / n.std(); a *= .55
    return np.clip(o / 2, -1.6, 1.6)
def at(m, x, y): return map_coordinates(m, [np.clip(y, 0, m.shape[0] - 1), np.clip(x, 0, m.shape[1] - 1)], order=1, mode="nearest")
class Field:
    def __init__(s, size=L.A2):
        s.size = size; s.shape = (int(size[1]) + 1, int(size[0]) + 1); s.y, s.x = np.mgrid[0:s.shape[0], 0:s.shape[1]].astype(float); z = np.zeros(s.shape); s.th, s.len, s.den, s.mess, s.tuft, s.curl = z.copy(), z + 14., z.copy(), z + .12, z + .5, z.copy(); s.reg = z.astype(int)
def grow(f, seed=0, big=11., small=3.4, extra=None):
    """Roots by density; tips drawn together in two sizes of tuft. Hairs follow the field of their own region (f.reg) even when they hang over the next one: angle is read at the root and only bent by curl."""
    g = np.random.default_rng(seed); p = f.den.ravel() / f.den.sum(); n = int(f.den.sum()); i = g.choice(len(p), n, p=p); r = np.c_[i % f.shape[1], i // f.shape[1]] + g.uniform(-.5, .5, (n, 2))
    if extra is not None: r = np.vstack([r, extra])
    n = len(r); x, y = r.T; reg = f.reg[np.clip(np.round(y).astype(int), 0, f.shape[0] - 1), np.clip(np.round(x).astype(int), 0, f.shape[1] - 1)]
    def tufts(mm, sd):
        h = np.random.default_rng(sd); W, H_ = f.size; q = np.mgrid[-mm:H_ + mm:mm, -mm:W + mm:mm].reshape(2, -1).T[:, ::-1] + h.uniform(-.55, .55, (int(np.ceil((H_ + 2 * mm) / mm)) * int(np.ceil((W + 2 * mm) / mm)), 2)) * mm; k = cKDTree(q).query(r)[1]; return q[k], h.normal(size=len(q))[k], h.random(len(q))[k]
    c1, a1, l1 = tufts(big, seed + 1); c2, a2, l2 = tufts(small, seed + 2); th = at(np.cos(f.th), x, y), at(np.sin(f.th), x, y); fx = np.round(y).astype(int).clip(0, f.shape[0] - 1), np.round(x).astype(int).clip(0, f.shape[1] - 1); th = f.th[fx]
    m = at(f.mess, x, y); tf = at(f.tuft, x, y); a = th + m * (1.1 * a1 + .9 * a2 + .8 * g.normal(size=n)) + (g.random(n) < .035) * g.normal(size=n) * .9; ln = at(f.len, x, y) * (.72 + .5 * l1) * (.75 + .4 * l2) * np.exp(g.normal(size=n) * .22)
    cv = at(f.curl, x, y) + .25 * a1 + .3 * a2 + .22 * g.normal(size=n); t = np.linspace(0, 1, 9); an = a[:, None] + cv[:, None] * (t - .25)[None] * np.minimum(1.3, ln / 12)[:, None]; st = ln[:, None] / 8; X = np.cumsum(np.concatenate([np.zeros((n, 1)), np.cos(an[:, 1:]) * st], 1), 1); Y = np.cumsum(np.concatenate([np.zeros((n, 1)), np.sin(an[:, 1:]) * st], 1), 1)
    d = np.c_[np.cos(a), np.sin(a)]; pull = np.zeros((n, 2))
    for c, k in ((c1, .34), (c2, .5)): o = r - c; side = o - (o * d).sum(1)[:, None] * d; pull -= side * k
    w = (t ** 1.4)[None, :, None] * tf[:, None, None]; Q = np.stack([X, Y], -1) + r[:, None] + pull[:, None] * w
    return dict(p=Q, root=r, reg=reg, a1=a1, a2=a2, l1=l1, l2=l2, g=g)
def ink(H, pens, share, keep=None):
    r = H["root"]; w = np.stack(np.broadcast_arrays(*share(r[:, 0], r[:, 1], H)), 1).clip(0); w = w / w.sum(1, keepdims=True).clip(1e-9); k = (w.cumsum(1) < H["g"].random(len(r))[:, None]).sum(1).clip(0, len(pens) - 1); ok = np.ones(len(r), bool) if keep is None else keep
    return [dict(p=H["p"][i], c=pens[k[i]][0], w=pens[k[i]][1]) for i in np.flatnonzero(ok)]
def crops(name, S, size, boxes, thread=T, ppmm=20):
    "Whole sheet beside crops of 60 x 45 mm (each box its x, y)."
    return show(name, S, thread, size, [(x, y, 60, 45) for x, y in boxes])
def cad(*q):
    "Outline from (x, y, b): each side is an arc whose height is b times its length (0 straight, + bulges to the left of travel in y-down = outwards when points go clockwise)."
    out = []
    for i, (x, y, b) in enumerate(q):
        a, z = A([x, y], float), A(q[(i + 1) % len(q)][:2], float); c = np.hypot(*(z - a)); t = np.linspace(0, 1, 60)[:-1]
        if abs(b) < 1e-4: out.append(a + (z - a) * t[:, None]); continue
        h = b * c; R = (c * c / 4 + h * h) / (2 * abs(h)); u = (z - a) / c; n = A([u[1], -u[0]]) * np.sign(b); m = (a + z) / 2 + n * (abs(h) - R); th0 = np.arctan2(*(a - m)[::-1]); d = 2 * np.arcsin(min(1., c / 2 / R)) if abs(h) < R else 2 * np.pi - 2 * np.arcsin(c / 2 / R); s = np.sign(b); out.append(m + R * np.c_[np.cos(th0 + s * d * t), np.sin(th0 + s * d * t)])
    return shapely.Polygon(np.vstack(out)).buffer(0)
def mask(f, g): shapely.prepare(g); return shapely.contains_xy(g, f.x, f.y)
def plain(name, gs, size=L.A2):
    "Look at shapes only, before they get a body."
    S = [s for g, a in gs for s in flat1(g, a)]; return show(name, S, T, size)
def flat1(g, a): x0, y0, x1, y1 = g.bounds; return inside(rows((x0 - 5, y0 - 5, x1 - x0 + 10, y1 - y0 + 10), 2.2, 1., K, a), g)
def roots(gs, f, amount=.8, seed=0):
    "Extra roots along the edges that hairs lean away from, so that the edge is cut."
    g = np.random.default_rng(seed); out = []
    for k, q in gs:
        for r in shapely.get_parts(q):
            c = shapely.get_coordinates(r.exterior.segmentize(.5))[:-1]; t = np.gradient(c, axis=0); t /= np.hypot(*t.T)[:, None] + 1e-9; n = np.c_[t[:, 1], -t[:, 0]] * (1 if r.exterior.is_ccw else -1); i = c - n * 1.5; ok = f.reg[np.round(i[:, 1]).astype(int).clip(0, f.shape[0] - 1), np.round(i[:, 0]).astype(int).clip(0, f.shape[1] - 1)] == k
            th = f.th[np.round(i[:, 1]).astype(int).clip(0, f.shape[0] - 1), np.round(i[:, 0]).astype(int).clip(0, f.shape[1] - 1)]; back = -(np.cos(th) * n[:, 0] + np.sin(th) * n[:, 1]); m = ok & (g.random(len(c)) < amount * .5 * back.clip(0) ** .7); out.append(c[m] - n[m] * g.exponential(.6, m.sum())[:, None] - n[m] * .3)
    return np.vstack(out)
class Velvet:
    "State of a pile: nap direction (c, s), ink shares P[k], pile height h, standing-up ridge r. wipe() pushes a blade through it."
    def __init__(v, f, P, th): v.f, v.P, v.c, v.s, v.h, v.r, v.on = f, [np.array(p, float) for p in P], np.cos(th), np.sin(th), np.ones(f.shape), np.zeros(f.shape), np.ones(f.shape)
    def wipe(v, path, width, seed=0, drag=70., turn=1., lift=60., press=.35, out=.0, slant=0.):
        """path: N x 2; width: blade length across; drag: mm of colour memory; lift: mm over which it leaves; press: how much pile it takes; slant: blade angle against the path (radians)."""
        f = v.f; p = res(path, 1.); n = normal(p); t = np.c_[n[:, 1], -n[:, 0]]; Ls = len(p); g = np.random.default_rng(seed); q = np.c_[f.x.ravel(), f.y.ravel()]; d, i = cKDTree(p).query(q); w = ((q - p[i]) * n[i]).sum(1); al = ((q - p[i]) * t[i]).sum(1); s = i + al - w * np.tan(slant); M = (np.abs(w) < width / 2) & (s > 0) & (s < Ls - 1) & (np.abs(al) < 2.5 + np.abs(w * np.tan(slant))); M = M.reshape(f.shape); W, Sg = w.reshape(f.shape), s.reshape(f.shape)
        nv = int(width) + 1; S_, V_ = np.meshgrid(np.arange(Ls), np.linspace(-width / 2, width / 2, nv), indexing="ij"); px = p[:, None] + n[:, None] * V_[..., None] + t[:, None] * (V_ * np.tan(slant))[..., None]; k = np.exp(-1 / (drag * np.exp(gaussian_filter1d(g.normal(size=nv), 1.2) * .9)))[None]
        load = at(v.h * v.on, px[..., 0], px[..., 1]); new = []; mass = np.zeros((Ls, nv)); acc = np.zeros(nv)
        for a in range(Ls): acc = acc * k[0] + load[a] * (1 - k[0]); mass[a] = acc
        for P in v.P:
            o = at(P * v.h * v.on, px[..., 0], px[..., 1]); acc = o[0].copy() * (1 - k[0]); r = np.zeros_like(o)
            for a in range(Ls): acc = acc * k[0] + o[a] * (1 - k[0]); r[a] = acc
            new.append(r / np.maximum(mass, .02))
        fade = ease(np.clip((Ls - 1 - Sg) / max(lift, .1), 0, 1)) if lift > 0 else np.ones(f.shape); a = np.where(M, fade, 0); iv = (W / width + .5) * (nv - 1); T_ = np.arctan2(t[:, 1], t[:, 0]); T_ = np.unwrap(T_)[i].reshape(f.shape) + .5 * W / width
        for j, r in enumerate(new): v.P[j] = v.P[j] * (1 - .85 * a) + .85 * a * map_coordinates(r, [Sg.clip(0, Ls - 1), iv.clip(0, nv - 1)], order=1)
        streak = gaussian_filter1d(g.normal(size=nv * 4), 2.2); streak /= streak.std(); st = streak[(iv * 4).clip(0, nv * 4 - 1).astype(int)]
        m_ = map_coordinates(mass, [Sg.clip(0, Ls - 1), iv.clip(0, nv - 1)], order=1); v.h = np.where(M, v.h * (1 - a * press * (1 + .5 * st).clip(.1, 2)), v.h); add = M & (v.on < .5) & (g.random(f.shape) < 1); v.on = np.where(add, np.maximum(v.on, (m_ * (1.0 + .5 * st) * out).clip(0, 1)), v.on)
        c, z = np.cos(T_), np.sin(T_); u = a * turn; v.c = v.c * (1 - u) + c * u; v.s = v.s * (1 - u) + z * u; e = np.hypot(v.c, v.s) + 1e-6; v.c /= e; v.s /= e
        side = np.exp(-((np.abs(w) - width / 2 - .7) / 1.1) ** 2).reshape(f.shape) * (np.abs(al).reshape(f.shape) < 3) * fade; end = np.exp(-((Sg - Ls - 1.5) / 3.) ** 2) * (np.abs(W) < width / 2 + 1) * (lift <= 1) * (np.hypot(f.x - p[-1, 0], f.y - p[-1, 1]) < width); v.r = np.maximum(v.r * (1 - a), np.maximum(.7 * side * (v.on > .3), end)); return v
    @property
    def th(v): return np.arctan2(v.s, v.c)
def dragged_in(on, P, th, mm=45., step=2., seed=0):
    "dragged, only where on: much faster for one object on empty paper."
    j, i = np.nonzero(on); x, y = i.astype(float), j.astype(float); ny, nx = th.shape; g = 1 + .75 * cloud(th.shape, 3.4, seed + 90).clip(-1, 1.3)[j, i]; c, s = np.cos(th), np.sin(th); o = [np.zeros(len(x)) for _ in P]; W = np.zeros(len(x))
    for k in range(int(2.6 * mm / step)):
        a, b = np.round(y).astype(int).clip(0, ny - 1), np.round(x).astype(int).clip(0, nx - 1); w = np.exp(-k * step / (mm * g)); W += w
        for q, p in zip(o, P): q += w * p[a, b]
        x, y = x - step * c[a, b], y - step * s[a, b]
    out = []
    for q, p in zip(o, P): z = p.copy(); z[on] = q / W; out.append(z)
    return out
def dragged(P, th, mm=60., step=1.5, seed=0):
    "Colour maps pulled along the nap: every place gets what lies upstream, with a memory of about mm that differs from streak to streak."
    ny, nx = th.shape; y, x = np.mgrid[0:ny, 0:nx].astype(float); g = 1 + .75 * cloud(th.shape, 3.4, seed + 90).clip(-1, 1.3); out = [np.zeros(th.shape) for _ in P]; W = np.zeros(th.shape); c, s = np.cos(th), np.sin(th)
    for k in range(int(2.6 * mm / step)):
        w = np.exp(-k * step / (mm * g)); W += w
        for o, p in zip(out, P): o += w * at(p, x, y)
        i, j = np.round(y).astype(int).clip(0, ny - 1), np.round(x).astype(int).clip(0, nx - 1); x, y = x - step * c[i, j], y - step * s[i, j]
    return [o / W for o in out]
def meet(th):
    "Where the nap runs apart (+) and where it runs together (-), per mm, a little smoothed."
    return gaussian_filter(np.gradient(np.cos(th), axis=1) + np.gradient(np.sin(th), axis=0), 1.6)
def nap(f, P, amt, seed, pens, under=1.1, top=.7, Lu=10., Lt=15., light=-2.2, matt=None, dark=None, wu=1., wt=.4):
    "Thick under-hairs in four wet colours and thin top hairs in four deep ones, over the whole field f.th."
    sh = .5 - .5 * np.cos(gaussian_filter1d(f.th, .01) - light); n2, n5 = cloud(f.shape, 13, seed + 40, 2), cloud(f.shape, 4, seed + 41); matt = np.zeros(f.shape) if matt is None else matt; a = (amt * (.55 + .8 * sh) * (1 + .3 * n2 + .22 * n5)).clip(0, 2.2); keep = f.th.copy(); f.th = keep + .14 * cloud(f.shape, 30, seed + 42, 2)
    f.mess = .10 + .75 * matt; f.tuft[:] = .8; f.curl = .3 * cloud(f.shape, 18, seed + 43) + 1.2 * matt * cloud(f.shape, 7, seed + 44); f.len = Lu * (1 + .25 * n2) * (1 - .45 * matt); f.den = under * a / (f.len * wu); H = grow(f, seed, 14., 4.5); S = ink(H, pens[:4], lambda X, Y, h: [at(p, X, Y) ** 1.5 for p in P])
    f.len = Lt * (1 + .3 * n2) * (1 - .5 * matt); f.den = top * a * (.3 + 1.1 * sh + 1.3 * matt) / (f.len * wt); H = grow(f, seed + 7, 12., 3.6); d = sh if dark is None else dark
    S += ink(H, pens[4:], lambda X, Y, h: [.75 * at(P[0], X, Y) + .8 * at(P[1], X, Y), at(P[2], X, Y), .8 * at(P[3], X, Y) + .3 * at(P[1], X, Y), .06 + .6 * at(d, X, Y) ** 2 + .5 * at(matt, X, Y) + .25 * (h["l1"] < .2)]); f.th = keep; return S
def weave(f, amt, seed, c1, c2, w=.5, pitch=1.9, ang=.12):
    "The ground under the pile: over and under, drawn only where amt says; threads thicken, slip and break."
    g = np.random.default_rng(seed); W, H_ = f.size; u, m = A([np.cos(ang), np.sin(ang)]), A([-np.sin(ang), np.cos(ang)]); n = int(np.hypot(W, H_) / pitch) + 4; J, I = np.mgrid[-n // 2:n // 2, -n // 2:n // 2]; c = A([W / 2, H_ / 2]) + (I.ravel() * pitch)[:, None] * u + (J.ravel() * pitch)[:, None] * m; ok = (c[:, 0] > 10) & (c[:, 0] < W - 10) & (c[:, 1] > 10) & (c[:, 1] < H_ - 10); c, i, j = c[ok], I.ravel()[ok], J.ravel()[ok]
    c = c + np.c_[at(cloud(f.shape, 26, seed + 1), *c.T), at(cloud(f.shape, 26, seed + 2), *c.T)] * 1.3; a = at(amt, *c.T); on = g.random(len(c)) < a; S = []
    for q, k in zip(c[on], ((i + j) % 2)[on]): d = (u if k else m) * pitch * .62 * g.uniform(.6, 1.25); e = g.normal(size=2) * .16; S.append(dict(p=A([q - d + e, q + g.normal(size=2) * .1, q + d]), w=w, c=c1 if k else c2))
    return S
def rub(f, th, path, R=30., grip=.5, step=4.):
    "A palm moves along path: nap under it turns into the direction it moves, most in its middle; later passes win. Returns the new direction and how much was rubbed."
    p = res(path, step); d = gaussian_filter1d(np.gradient(p, axis=0), 1.5, axis=0); d /= np.hypot(*d.T)[:, None] + 1e-9; c, s = np.cos(th), np.sin(th); w_ = np.zeros(f.shape); ny, nx = f.shape
    for (x, y), (u, v) in zip(p, d):
        a, b, i, j = int(max(0, x - R)), int(min(nx, x + R + 1)), int(max(0, y - R)), int(min(ny, y + R + 1))
        if b <= a or j <= i: continue
        q = np.hypot(f.x[i:j, a:b] - x, f.y[i:j, a:b] - y) / R; w = grip * ease(np.clip((1 - q) * 1.6, 0, 1)); off = (-(f.x[i:j, a:b] - x) * v + (f.y[i:j, a:b] - y) * u) / R * .55; cu, su = u - v * off, v + u * off
        c[i:j, a:b] = c[i:j, a:b] * (1 - w) + cu * w; s[i:j, a:b] = s[i:j, a:b] * (1 - w) + su * w; w_[i:j, a:b] = np.maximum(w_[i:j, a:b], w)
    return np.arctan2(s, c), w_
def wash(f, dens, seed, pens, share, w=3., L_=34.):
    "Wet ground: broad short strokes along the nap, laid with gaps and overlaps of their own."
    f.th = f.th + .22 * cloud(f.shape, 26, seed); f.mess = np.full(f.shape, .07); f.tuft = np.zeros(f.shape); f.curl = np.zeros(f.shape); f.len = np.full(f.shape, L_); f.den = (dens / (L_ * w)).clip(0); H = grow(f, seed + 1); return ink(H, pens, share)
def wool(f, cover, w, L_, width, pitch, seed, mess=.1, follow=.8, wob=.25, tip=.45, keep=None):
    """Tufts drawn without lifting: out along one hair, back along the next. cover: layers of ink wanted (map); L_, width, pitch in mm (numbers or maps).
    Returns paths, roots, and a random number per tuft (to choose its pen)."""
    g = np.random.default_rng(seed); m = lambda v: np.broadcast_to(np.asarray(v, float), f.shape); L_, width, pitch, mess, wob = m(L_), m(width), m(pitch), m(mess), m(wob); dens = (cover / (L_ * .82 * w * (width / pitch))).clip(0); mx = np.quantile(dens, .999) + 1e-12; N_ = int(mx * dens.size); q_ = (np.arange(N_)[:, None] * A([.7548776662466927, .5698402909980532]) + g.random(2)) % 1; jx, jy = (q_[:, 0] * f.shape[1]).astype(int), (q_[:, 1] * f.shape[0]).astype(int); ok_ = (np.arange(N_) * .6180339887 + g.random(N_) * .35) % 1 < dens[jy, jx] / mx; jx, jy = jx[ok_], jy[ok_]; z_ = g.permutation(len(jx)); jx, jy = jx[z_], jy[z_]; n = len(jx); C, S_ = np.cos(f.th), np.sin(f.th); out = []; ny, nx = f.shape; t = np.linspace(0, 1, 6)
    for x, y in zip(jx, jy):
        l, k, p = L_[y, x], max(3, int(round(width[y, x] / pitch[y, x] * g.uniform(.6, 1.4)))), pitch[y, x]; a = np.arctan2(S_[y, x], C[y, x]) + mess[y, x] * g.normal(); u, v = np.cos(a), np.sin(a); X, Y = int(min(nx - 1, max(0, x + u * l * .8))), int(min(ny - 1, max(0, y + v * l * .8))); b = np.arctan2(S_[Y, X], C[Y, X]); d = (b - a + np.pi) % (2 * np.pi) - np.pi; d = follow * np.clip(d, -1.2, 1.2) + wob[y, x] * g.normal()
        off = (np.arange(k) - (k - 1) / 2) * p * (1 if g.random() < .5 else -1) + g.normal(size=k) * p * .35; s = off / (abs(off).max() + 1e-6); ll = l * (1 - tip * s * s * g.random()) * (.72 + .5 * g.random(k)); base = -l * .5 + (g.normal(size=k) * .09 + .12 * s * s) * l; q = base[:, None] + ll[:, None] * t; lat = off[:, None] * (1 - .28 * t) + p * .3 * g.normal(size=(k, 6)).cumsum(1) * .35; q[1::2] = q[1::2, ::-1]; lat[1::2] = lat[1::2, ::-1]
        q, lat = q.ravel(), lat.ravel(); h = d * (q / l) ; cx = q * np.cos(h * .5) - lat * np.sin(h); cy = q * np.sin(h * .5) + lat * np.cos(h); out.append(np.c_[x + cx * u - cy * v, y + cx * v + cy * u])
    return out, np.c_[jx, jy].astype(float), g.random(n)
def soft(p, n=3):
    "Round the turns (corner cutting)."
    for _ in range(n): q = np.empty((2 * len(p) - 2, 2)); q[0::2] = .75 * p[:-1] + .25 * p[1:]; q[1::2] = .25 * p[:-1] + .75 * p[1:]; p = q
    return p
def dye(W, pens, share, n=2):
    P_, r, u = W
    if not len(P_): return []
    w = np.stack(np.broadcast_arrays(*share(r[:, 0], r[:, 1])), 1).clip(0); w = w / w.sum(1, keepdims=True).clip(1e-9); k = (w.cumsum(1) < u[:, None]).sum(1).clip(0, len(pens) - 1); return [dict(p=soft(p, n), c=pens[j][0], w=pens[j][1]) for p, j in zip(P_, k)]

def combed(f, dens, L0, L1, seed, stray=.05, on=None):
    "Single long hairs that follow the nap, each a little off its own way; stops where on is False. dens: hairs per mm2 (map)."
    g = np.random.default_rng(seed); n = g.poisson(dens.sum()); i = g.choice(dens.size, n, p=dens.ravel() / dens.sum()); x, y = i % f.shape[1] + g.uniform(-.5, .5, n), i // f.shape[1] + g.uniform(-.5, .5, n); C, S_ = np.cos(f.th), np.sin(f.th); l = g.uniform(L0, L1, n) * g.uniform(.4, 1, n); h = 1.2; m = int(L1 / h); P_ = np.full((m, n, 2), np.nan); al = np.ones(n, bool); a0 = g.normal(size=n) * stray; w = np.zeros(n); r = np.c_[x, y].copy()
    for k in range(m):
        P_[k][al] = np.c_[x, y][al]; j, q = np.round(y).astype(int).clip(0, f.shape[0] - 1), np.round(x).astype(int).clip(0, f.shape[1] - 1); w = .96 * w + .25 * stray * g.normal(size=n); a = np.arctan2(S_[j, q], C[j, q]) + a0 + w; x, y = x + h * np.cos(a), y + h * np.sin(a); al &= k * h < l
        if on is not None: al &= on[np.round(y).astype(int).clip(0, f.shape[0] - 1), np.round(x).astype(int).clip(0, f.shape[1] - 1)]
    out = [P_[~np.isnan(P_[:, k, 0]), k] for k in range(n)]; ok = [k for k in range(n) if len(out[k]) > 5]; return [out[k] for k in ok], r[ok], g.random(len(ok))
