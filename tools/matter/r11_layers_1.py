"""Q1. The same scatter three times. Nothing is drawn but where the pens almost agree."""
from r11_layers_lib import *
def field(q, zeros, reach, big, twist):
    "Offset with chosen still points. zeros: (x, y, turn) with turn +1 or -1 (a centre or a crossing), 2, -2 ..."
    z = q[:, 0] + 1j * q[:, 1]; f = np.exp(1j * twist(q))
    for x, y, k in zeros:
        d = (z - (x + 1j * y)); d = d / np.sqrt(1 + abs(d / reach) ** 2) / reach; f = f * (d if k > 0 else d.conj()) ** abs(k)
    m = abs(f); f = f / np.maximum(m, 1e-9) * big * np.tanh(m); return np.c_[f.real, f.imag]
def q01():
    W, H = 780, 560; p = poisson(W, H, 4.3, 3); n = noise(W, H, 90, 4); r = np.random.default_rng(5)
    zeros = [(170, 190, 1), (395, 130, -2), (600, 300, 1), (330, 400, 2), (690, 95, -1), (90, 470, -1)]
    v = field(p, zeros, 110, 26, lambda q: 1.5 * n.at(q) + 1.2)
    a = r.uniform(0, np.pi, len(p)); L = 1.5; h = np.c_[np.cos(a), np.sin(a)] * L / 2
    out = []
    for c, k in ((RED, 0), (INK, 1), (BLUE, 2)):
        c0 = p + k * v; ok = (c0 > 8).all(1) & (c0 < [W - 8, H - 8]).all(1); out += [dict(p=np.c_[[x - y, x, x + y]], w=.55, c=c) for x, y in zip(c0[ok], h[ok])]
    put("q01-almost-the-same-dust", out, (W, H), "One scatter of short marks drawn three times, each time carried a little by a flow; the flow shows only near its still points.", (330, 250, 180, 150))
q01()
