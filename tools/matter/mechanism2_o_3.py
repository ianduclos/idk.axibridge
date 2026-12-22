"""mechanism2 (o), the steal: f1's folding. The arms work through a folded packet; the packet is opened."""
from mechanism2_o_lib import *
from mechanism2_o_2 import chain, wind
from mechanism2_f_carry import folds

def opened(seed, n=3, pleats=2, halves=1, spread=pi, wide=(18, 45), deal="same", as_="wire", w=5., plate=False, stops=0, thick=1, size=(300, 218)):
    """deal: what each leaf gets. same: one moment through all; time: the next moment in every leaf; next: the next arm in every leaf; ends: only the outer two leaves."""
    r = rg(seed, 21); W, H = 262, 182; St = folds(r, W, H, pleats=pleats, wide=wide, halves=halves, spread=spread); V = np.vstack([q[0] for q in St]); lo, ex = V.min(0), np.ptp(V, 0)
    C, S = chain(r, n, (300, 218)); al = np.vstack(C); k = (ex * r.uniform(.95, 1.25)) / np.ptp(al, 0); k = np.clip(k, k.min(), k.min() * 1.6); f = lambda p: (p - al.min(0)) * k + lo + (ex - np.ptp(al, 0) * k) / 2; C = [f(c) for c in C]; S = [f(A(q)) for q in S]
    j = int(r.integers(240)); d = int(r.integers(9, 30)); out = Sh(seed); out.st = []; off = A([(300 - W) / 2, (218 - H) / 2]); ws = [w * r.uniform(.6, 1.6) for _ in range(n)]; res = []
    def layer(i):
        s = Sh(seed * 31 + i); t = (j + (d * i if deal == "time" else 0)) % 240
        for q in ([i % n] if deal == "next" else range(n)):
            a, b = C[q][t], C[q + 1][t]; g = slot(a, b, ws[q]); m = as_ if as_ != "both" else ("wire", "itself")[(q + i) % 2]
            if m == "wire": wind(s, g, a, b, rg(seed, 3, i, q), .95, z=q * 3, tail=0); s.bo.append((g, q * 3 - .5))
            elif m == "room":
                g = unary_union([slot(C[q][x], C[q + 1][x], ws[q]) for x in range(0, 240, 3 if not stops else 240 // stops)]).buffer(1).buffer(-.8).simplify(.04); s.part(g, -9, solid=False)
            else: s.part(g, q * 3); s.part(disc(b, ws[q] * .25), q * 3 + 1, solid=False)
        return s.out((400, 400), -200)[0]
    same = layer(0) if deal in ("same", "ends") else None
    for i, (P, M, t, up) in enumerate(St):
        if deal == "ends" and 0 < i < len(St) - 1: continue
        for e in (same or layer(i)):
            for q in lines(LineString(e["p"]).intersection(Polygon(P))):
                if np.hypot(*np.diff(q, axis=0).T).sum() > .4: res.append(dict(p=q @ M.T + t + off, w=e["w"]))
    if plate: res += [dict(p=q["p"], w=.4) for q in (lambda s: (s.part(box(*off, *(off + [W, H]))), s.out())[1][0])(Sh(seed))]
    return res, size

if __name__ == "__main__":
    J = [("a", 1, {}), ("b", 2, dict(deal="time", as_="itself")), ("c", 3, dict(deal="time")), ("d", 4, dict(deal="next", n=5, pleats=3)), ("e", 5, dict(deal="same", as_="both", spread=.4, w=8.)), ("f", 6, dict(deal="ends", n=4, pleats=3)),
         ("g", 7, dict(deal="time", as_="room", stops=5)), ("h", 8, dict(deal="time", as_="both", pleats=1, w=11., n=2)), ("i", 9, dict(deal="next", as_="both", n=6, pleats=4, spread=0., w=4.)), ("j", 10, dict(deal="time", as_="wire", pleats=0, halves=2, n=4, w=7.)), ("k", 11, dict(deal="time", as_="both", pleats=0, halves=1, n=3, w=7.)), ("l", 12, dict(deal="time", as_="itself", pleats=5, n=2, w=14., spread=.2))]
    for n, s, k in J: go("o-3-open-" + n, s, opened, **k)
