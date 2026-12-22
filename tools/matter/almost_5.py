"""Turn: the source has no character at all (one line ploughing the page, or winding inward). Whatever happens on the sheet was wanted by a reader."""
import sys; from almost_lib import *; from almost_4 import cut
def plough(size, m, gap, d=.8, a=0., vert=False):
    W, H = size; X, Y = (H, W) if vert else (W, H); p = []; y = m; s = 0
    while y <= Y - m: p += [[m, y], [X - m, y]][::1 if s % 2 == 0 else -1]; y += gap; s += 1
    p = np.array(p, float); p = p[:, ::-1] if vert else p; return rs(p, d)
def wind(size, m, gap, d=.8):
    W, H = size; x0, y0, x1, y1 = m, m, W - m, H - m; p = [[x0, y0]]
    while x1 - x0 > 2 * gap and y1 - y0 > 2 * gap: p += [[x1, y0], [x1, y1], [x0, y1], [x0, y0 + gap]]; x0 += gap; y0 += gap; x1 -= gap; y1 -= gap; p += [[x0, y0]]
    return rs(np.array(p, float), d)
def ring(size, m, gap, d=.8):
    R = min(size) / 2 - m; t = np.linspace(0, 1, 40000); a = 2 * pi * R / gap * t; q = np.c_[np.cos(a) * size[0] / min(size), np.sin(a) * size[1] / min(size)] * (R * (1 - t))[:, None] + np.array(size) / 2; return rs(q, d)
def readers(seed, name, size, P, K=3, looks=(900,), ws=(.4,), cols=(ink.INK,), shift=(0, 0), span=(.004, .3), argue=True, hold=.93, skip=(), first=None):
    """argue: each sees the sheet so far; else each alone"""
    r = np.random.default_rng(seed); eye = Eye(); pap = Paper(size, 2.); blank = Paper(size, 2.); out = []; info = []; said = set(skip) | {"envelope", "sticky_note", "book", "cardboard_box", "newspaper", "whiteboard", "calendar", "receipt"}
    for k in range(K):
        w = ws[k % len(ws)]; O = (P[k % len(P)] if isinstance(P, list) else P) + np.array(shift) * k; pp = pap if argue else blank; look = lambda Q: pp.look([(Q, w)])
        R = eye.read([look(O)])[0]; word = max((l for l in R if l not in said), key=lambda l: R[l]); said.add(word)
        keep, a, b = cut(eye, r, size, O, word, look, looks[k % len(looks)], hold=hold, span=span); pap.put(O[keep], w)
        out.append(dict(p=O[keep], w=w, c=cols[k % len(cols)])); info.append((word, round(a, 4), round(b, 3), round(float(keep.mean()), 2)))
    print(name, info, flush=True); ink.save("almost", name, out, size, seed, dict(proc="readers", words=info)); return out
A, B, C = (300, 218), (218, 300), (240, 240)
J = {
 "1": lambda: readers(41, "e41-plough", A, plough(A, 14, 6), K=1, looks=(500,), ws=(.5,)),
 "2": lambda: readers(42, "e42-plough-three", B, plough(B, 16, 5), K=3, looks=(500, 900, 300), shift=(1.2, 1.2), ws=(.4, .4, 1.6)),
 "3": lambda: readers(43, "e43-wind", C, wind(C, 14, 7), K=2, looks=(700, 500), ws=(.5, 1.8), shift=(3.5, 3.5)),
 "4": lambda: readers(44, "e44-ring", C, ring(C, 14, 5), K=2, looks=(500, 900), ws=(.4, 1.4)),
 "5": lambda: readers(45, "e45-warp-weft", A, [plough(A, 14, 6), plough(A, 14, 6, vert=True)], K=2, looks=(400, 400), ws=(.45,)),
 "6": lambda: readers(46, "e46-plough-patient", A, plough(A, 14, 9), K=6, looks=(500, 150), shift=(1.1, 1.1), ws=(.35,), argue=False, span=(.002, .12))}
if __name__ == "__main__":
    for a in sys.argv[1:]: J[a]()
