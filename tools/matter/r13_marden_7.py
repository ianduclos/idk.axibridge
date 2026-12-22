"""Stolen bodies, and a cover-up."""
import json
from r13_marden_lib import *
from r13_marden_3 import corner
def n13_nothing_stands_out():
    "A tangle pulled tight, taken from another helper. The paper round it is raised until it is as dark as the lighter half of the tangle. Those parts sink in and stay only as places where the strokes run another way. What was darker cannot be taken back, and it stands there alone."
    d = json.loads((OUT / "r13-open/all/n01-ruled-sheet-stirred.json").read_text()); W, H = [int(v) for v in d["size"]]; r = np.random.default_rng(4); s = [dict(p=A(q["p"], float), w=q["w"], c=INK) for q in d["strokes"] if len(q["p"]) > 1]; T = Tone(W, H).ink(s); g = T.look(3); print(W, H, len(s), "tone before", np.round(np.percentile(g, [5, 50, 95]), 2))
    o = T.cover(arm(W, H, .33, r, long=(70, 300), turn=.1, lean=.04), .62, w=.5, k=1, least=20, slack=.05); g = T.look(3); print("tone after", np.round(np.percentile(g, [5, 50, 95]), 2)); return s + o, (W, H)
def n14_the_cover_up():
    "One line, drawn by mistake. It is painted out, so there is a patch. The patch is painted out, so there is a larger patch. Four more pens in a fixed order, each hiding what the last one did to hide."
    W, H = 760, 560; r = np.random.default_rng(6); a = corner(W, H, (170, 130), (120, 420), 27, hug=95, most=6); s = [dict(p=res(a, .5), w=2., c=INK)]; T = Tone(W, H).ink(s); q = np.dstack(np.meshgrid(np.arange(W) + .5, np.arange(H) + .5)).reshape(-1, 2); w = Wire([a], 1.); D = w.near(q)[0].reshape(H, W); o = []; m = -26.
    from shapely.geometry import LineString
    for k, (c, reach, L) in enumerate(((INK, 9, (30, 90)), (BLUE, 24, (40, 120)), (GREEN, 46, (50, 150)), (ORANGE, 76, (60, 190)), (RED, 118, (70, 240)))):
        seg = np.diff(a, axis=0); ang = np.arctan2(seg[:, 1], seg[:, 0]); st = []; n = int(W * H * (.10 + .12 * k) / (np.mean(L) * .4))
        for _ in range(n):
            i = r.choice(len(seg), p=np.hypot(*seg.T) / np.hypot(*seg.T).sum()); u = a[i] + seg[i] * r.uniform(-.05, 1.05); nn = A([-np.sin(ang[i]), np.cos(ang[i])]); u = u + nn * r.uniform(-reach, reach); t = ang[i] + k * .42 + r.normal(0, .05); l = r.uniform(*L) / 2; st.append(A([u - A([np.cos(t), np.sin(t)]) * l, u + A([np.cos(t), np.sin(t)]) * l]))
        want = np.where(D < reach + r.normal(0, 1), .62, 0); z = T.cover(st, want, w=.5, c=c, k=1, least=24, slack=.05); o += z; print(c, len(z), "strokes; the line stands out by", round(seen(T, a), 2), "; dark paper", round(float((T.look(3) > .4).mean()), 2))
    return s + o, (W, H)
if __name__ == "__main__": run(globals())
