"""Fourth turn: blind spots. A reader cannot see one part of the sheet, and its line is not drawn there. The other readers know nothing of the hole.
auto(seed): everything about a sheet follows from its seed; used for the unpicked run."""
import sys; from almost_lib import *; from shapely.geometry import LineString; from almost_3 import normals; from almost_4 import cut; from almost_6 import states, NAMES
def split(p, inside):
    e = np.flatnonzero(np.diff(np.r_[0, (~inside).astype(int), 0])); return [p[a:b] for a, b in zip(e[::2], e[1::2]) if b - a > 3]
def sheet(seed, name, S, K, gap, ws, cols, looks, n, blind=(), span=(.004, .26), hold=.93, m=10, **kw):
    """blind: one entry per reader, None or a box (x0,y0,x1,y1) as fractions of the sheet"""
    r = np.random.default_rng(seed); eye = Eye(); P, ks = states(r, S, n, m=m, **kw); print(name, len(P), ks, flush=True); N = normals(P); done = []; out = []; info = []; said = set(NAMES)
    base = Paper(S, 2.)
    for k in range(K):
        w = ws[k % len(ws)]; O = P + N * (k - (K - 1) / 2) * gap; b = blind[k % len(blind)] if blind else None
        box = [b[0] * S[0], b[1] * S[1], b[2] * S[0], b[3] * S[1]] if b else None
        def look(Q):
            im = base.look([(Q, w)], px=9999)
            if box: ImageDraw.Draw(im).rectangle([v * 2 for v in box], fill=252)
            im.thumbnail((300, 300), Image.LANCZOS); return im
        R = eye.read([look(O)])[0]; word = max((l for l in R if l not in said), key=lambda l: R[l]); said.add(word)
        keep, a, c = cut(eye, r, S, O, word, look, looks[k % len(looks)], hold=hold, span=span); Q = O[keep]
        if box: q = rs(Q, .25); q = split(q, (q[:, 0] > box[0]) & (q[:, 0] < box[2]) & (q[:, 1] > box[1]) & (q[:, 1] < box[3]))
        else: q = [Q]
        for s in q: base.put(s, w); s = np.array(LineString(s).simplify(.03).coords); out.append(dict(p=s, w=w, c=cols[k % len(cols)]))
        info.append((word, round(a, 3), round(c, 3), round(float(keep.mean()), 2), b))
    last = eye.read([base.look()])[0]; last = sorted(((round(v, 3), l) for l, v in last.items()), reverse=True)[:6]
    print('  ', info, '\n   the sheet now says', last, flush=True); ink.save("almost", name, out, S, seed, dict(proc="blind" if blind else "states+argue", states=ks, words=info, gap=gap, says=last)); return out
A, B, C, D, E_ = (300, 218), (218, 300), (240, 240), (300, 130), (300, 180)
BL, GR, RD, OR = "#205EA6", "#24837B", "#AF3029", "#BC5215"
def auto(seed, name):
    r = np.random.default_rng(seed + 90000); K = int(r.choice([1, 2, 2, 3, 3, 4, 5])); S = [A, B, C, E_, A][r.integers(5)]
    ws = [[.4], [.35, .35, 1.4], [.4, 2.2], [.5, .3], [1.1, .3, .3]][r.integers(5)]; cols = [[ink.INK], [ink.INK], [ink.INK, BL], [ink.INK, ink.INK, RD], [GR, ink.INK]][r.integers(5)]
    if K == 1: ws, cols = [.5], [ink.INK]
    def box(): w, h = r.uniform(.16, .42), r.uniform(.2, .5); x, y = r.uniform(.12, .85 - w), r.uniform(.12, .85 - h); return (x, y, x + w, y + h)
    blind = [box() if r.random() < .6 else None for _ in range(K)] if r.random() < .5 and K > 1 else ()
    return sheet(seed, name, S, K, r.uniform(.9, 2), ws, cols, [int(v) for v in r.choice([180, 350, 550], 3)], int(r.integers(6, 13)), blind)
b0 = (.36, .28, .62, .7)
J = {
 "1": lambda: sheet(71, "g71-blind", A, 4, 1.2, [.35, .35, 1.4, .35], [ink.INK], [400, 300], 9, [b0, b0, None, b0]),
 "2": lambda: sheet(72, "g72-blind-colour", C, 3, 1.6, [2.0, .4, .4], [OR, GR, ink.INK], [300, 500], 9, [b0, None, (.1, .5, .4, .9)]),
 "3": lambda: sheet(73, "g73-dense", B, 3, 1.2, [.35], [ink.INK], [220], 16),
 "4": lambda: sheet(74, "g74-dense-two", A, 2, 1.8, [.4, 1.6], [ink.INK], [300, 700], 15),
 "5": lambda: sheet(75, "g75-single-blind", E_, 2, 1.0, [.45], [ink.INK, BL], [250], 12, [(.3, .2, .75, .55), (.5, .4, .85, .9)])}
if __name__ == "__main__":
    for a in sys.argv[1:]:
        if a in J: J[a]()
        else: auto(int(a), f"run-{a}")
