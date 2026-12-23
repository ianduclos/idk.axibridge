"""Round 18, cover: bodies for a layout, with the paint and the scraping of round 17. Four pens for everything.
    B = Body(size, pieces, tempers, seed); B.above(i, j, map)   map 1 where piece i lies over j, 0 where under
    f = B.f(i)    the fields of piece i, as they were on its own film (halves of one film share them); B.v[i] how much of it is there; B.pull(i, tips) threads towards its points
    B.lay(i, pen, amount, angle, long, turn)      then  S = B.draw(pens)"""
import sys
from r17_cover_paint import *
import r18_lib as L18
import r18_cover_lay as Y
T8 = "r18-cover"
_F = {}
def fields(seed):
    if seed in _F: return _F[seed]
    F = Mat((594, 420), 0.); f = dict(low=F.fract(120, 3 + seed, 3), mid=F.fract(28, 13 + seed, 4), wide=F.fract(170, 63 + seed, 2), rub=F.fract(9, 71 + seed, 4), fine=F.fract(4, 33 + seed, 3), warp=F.noise(60, 81 + seed)); a, b = F.curl(120, 95 + seed), F.curl(30, 97 + seed); f |= dict(ax=np.cos(2 * a), ay=np.sin(2 * a), bx=np.cos(2 * b), by=np.sin(2 * b)); _F[seed] = f; return f
class Body:
    def __init__(s, size, pieces, tempers, seed=0):
        s.M = M = Mat(size, 9.); s.p, s.seed, s.items = pieces, seed, []; s.E = [edge(M, p["g"], temper_(M, t), 5 + i + seed, *(t[-1] if t and isinstance(t[-1], dict) is False and len(t[-1]) == 2 else (8, 30))) for i, (p, t) in enumerate(zip(pieces, tempers))]; s.cut = [temper_(M, t) > .5 for t in tempers]; s.T = [e[0] for e in s.E]; s.d = [e[2] for e in s.E]; s.thin = [np.ones(M.x.shape) for _ in pieces]; s.v = [t.copy() for t in s.T]
    def above(s, i, j, m, push=.74): m = np.broadcast_to(m, s.M.x.shape); s.v[i] = s.v[i] * (1 - push * s.T[j] * (1 - m)); s.v[j] = s.v[j] * (1 - push * s.T[i] * m)
    def f(s, i, film=None, k=None):
        p = s.p[i]; q = p["M"]; sc = np.sqrt(abs(np.linalg.det(q))); z = (s.M.P - p["t"]) @ np.linalg.inv(q).T * sc + A([137.3, 71.9]) * (film if film is not None else i); w = {n: map_coordinates(m, [z[..., 1] / H, z[..., 0] / H], order=1, mode="wrap") for n, m in fields(s.seed).items()}; turn = np.arctan2(q[1, 0], q[0, 0]); w["a"] = .5 * np.arctan2(w["ay"], w["ax"]) + turn; w["b"] = .5 * np.arctan2(w["by"], w["bx"]) + turn; w["z"] = z; return w
    def pull(s, i, tips, power=1.6):
        c = sn = 0.
        for t in tips: e = s.M.P - A(t, float); r = np.hypot(e[..., 0], e[..., 1]) + 2; a = np.arctan2(e[..., 1], e[..., 0]); w = r ** -power; c = c + w * np.cos(2 * a); sn = sn + w * np.sin(2 * a)
        return .5 * np.arctan2(sn, c)
    def needle(s, i, tips, mm=34., least=.3):
        for t in tips: s.thin[i] = s.thin[i] * (least + (1 - least) * np.clip(np.hypot(s.M.x - t[0], s.M.y - t[1]) / mm, 0, 1))
    def lip(s, i, w=1.1): return np.exp(-((s.d[i] - .9) / w) ** 2) * (s.T[i] > .5)
    def lay(s, i, pen, amount, ang, long, turn): s.items.append((pen, i, np.clip(amount, 0, 1.2) * s.v[i] * s.thin[i], s.E[i][1](np.broadcast_to(ang, s.M.x.shape)), long, turn))
    def draw(s, pens, n=260000):
        S = []
        for q, (pen, i, T_, a, long, turn) in enumerate(sorted(s.items, key=lambda t: t[0])): S += lay(T_ * s.M.on * np.where(s.cut[i], s.d[i] > .52 * pens[pen][1] + .1, 1), a, pens[pen][1], pens[pen][0], n, long, turn, 11 + q + s.seed)
        return crop(S, (9.5, 9.5, s.M.W - 19, s.M.Hh - 19))
def temper_(M, t):
    p = [q for q in t if len(q) == 4]
    if not p: return np.ones(M.x.shape)
    d = np.stack([np.hypot(M.x - a, M.y - b) / k for a, b, _, k in p]); i = d.argmin(0); return np.where(d.min(0) < 1, A([q[2] for q in p])[i], 1.)
def look(name, S, size, boxes):
    f = L18.look(name, S, T8, size); from PIL import Image; ims = [Image.open(f)]; ims[0].thumbnail((1400, 1400), Image.LANCZOS)
    for x, y in boxes:
        near = [s for s in S if s["p"][:, 0].max() > x - 3 and s["p"][:, 0].min() < x + 63 and s["p"][:, 1].max() > y - 3 and s["p"][:, 1].min() < y + 48]
        if near: g = L18.paint(near, size, 14, (x, y, 60, 45)); g.thumbnail((620, 620), Image.LANCZOS); ims.append(g)
    a = ims[0]; Z = Image.new("RGB", (a.width + 630, max(a.height, sum(i.height + 8 for i in ims[1:]))), "#888"); Z.paste(a, (0, 0)); y = 0
    for i in ims[1:]: Z.paste(i, (a.width + 10, y)); y += i.height + 8
    Z.save(f.with_name(name + "-all.jpg"), quality=88)
