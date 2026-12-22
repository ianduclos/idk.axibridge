"""Matter round 3, surface: FOLDED.

A sheet is folded flat into a packet, a surface is written straight across the packet, and the sheet is opened. Then it is folded
another way and written again, but the pen only takes on paper that is still clean. And again, until as much white is left as was
asked for. Every piece keeps the direction and the seams of the day it was written; the white is wherever the paper was hidden
every time. Nothing is outlined.

    .local/gesture/.venv/bin/python tools/matter/surface_gen.py --seed 5 --count 3 --set white=0.4 --set written=crowd
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from scipy.ndimage import label
from surface_f import *

PARAMS = dict(
    white=dict(default=-1., min=-1., max=.95, help="How much of the sheet must stay bare; folding stops before it would go under this (-1: the seed picks, from almost all to none)."),
    foldings=dict(default=8, min=1, max=12, help="The most times the sheet may be folded, written and opened."),
    folds=dict(default=-1, min=-1, max=40, help="How many pleats go into one folding besides the first fold in half (0 is a single fold; -1: the seed picks, one as likely as six)."),
    width=dict(default=30., min=2., max=60., help="How wide a pleat can be, in mm: narrow pleats tear the writing into strips, wide ones leave slabs."),
    stray=dict(default=1., min=0., max=1., help="How far the folds stray from one shared direction (0: all parallel, 1: any direction)."),
    written=dict(default="auto", choices=["auto", "crowd", "stopping"], help="What is written on the packet: a crowd of marks whose seams wander, or strokes that run until they meet another (auto: crowd if white remains, stopping strokes if the sheet fills)."),
    hands=dict(default=2, min=1, max=3, help="How many different marks take turns from one writing to the next, so the days can be told apart."),
    side=dict(default="both", choices=["both", "front", "back"], help="Which writing is shown: what landed on the front (black), on the back of the paper (red), or both."),
    lift=dict(default=-1., min=-1., max=25., help="Mm from a fold over which the pen loses the paper, unevenly, so one edge of a piece is hard and another crumbles (-1: the seed picks, often none)."),
    join=dict(default=-1., min=-1., max=1., help="How much the dark seams belong to the paper rather than to the day, so they carry on across the white from one piece to the next (-1: more when more white remains)."),
)

LEAST = 10.   # mm: no piece narrower than this is written (a strip one row high reads as lettering). A rule, not a dial.
GROW = 0.     # later writings could use larger marks (probe f-g16); left off.


def _act(r):
    """A mark that is not a letter: hung under the line as often as over it, and leaning."""
    a = invent(r, 3).copy()
    if r.random() < .6: a[:, 1] *= -1
    a[:, 0] += r.uniform(-.55, .55) * a[:, 1]; a[:, 0] = (a[:, 0] - a[0, 0]); a[:, 0] /= max(a[-1, 0], .3); return a


def _wide(pk, least):
    """Blank out every piece of the packet narrower than `least` mm: a strip one row high always reads as lettering."""
    rad = least / 2; core = pk.dist >= rad; d, (iy, ix) = distance_transform_edt(~core, return_indices=True); ok = (d / pk.k <= rad * 1.5) & (pk.a[iy, ix] == pk.a); pk.a = np.where(ok, pk.a, -1); return pk


def _opened(m, rad):
    """Only the part of a region that is at least 2*rad px wide."""
    core = distance_transform_edt(m) >= rad; return m & (distance_transform_edt(~core) <= rad * 1.5)


def _turned(S, th):
    c, s = np.cos(th), np.sin(th); R = A([[c, -s], [s, c]]); return [(P @ R.T, M @ R.T, t, up) for P, M, t, up in S]


def generate(seed, **params):
    p = {k: v["default"] for k, v in PARAMS.items()}; p.update(params); r0 = rg([seed, 77]); W, H = (218, 300) if r0.random() < .7 else (300, 218)
    white = float(p["white"]) if p["white"] >= 0 else float(r0.choice([.8, .62, .45, .3, .15, 0.])); nf = int(p["folds"]) if p["folds"] >= 0 else int(r0.choice([0, 0, 1, 2, 3, 4, 6, 9]))
    written = p["written"] if p["written"] != "auto" else ("crowd" if white > .1 else "stopping"); lift = float(p["lift"]) if p["lift"] >= 0 else float(r0.choice([0, 0, 0, 9, 14, 20]))
    join = float(p["join"]) if p["join"] >= 0 else min(.85, 1.6 * white); grow = GROW; lean = r0.uniform(0, np.pi); spread = np.pi * float(p["stray"]); wide = (max(1.5, .25 * p["width"]), max(2.5, float(p["width"])))
    least = LEAST
    if written == "stopping": nf = min(nf, 2); wide = (wide[0] * 1.6, wide[1] * 1.6); least *= 1.6
    acts = [_act(rg([seed, 5, h])) for h in range(int(p["hands"]))]; mark, gap = 3., 3.3; G = sheet_field(seed + 900, W, H, mark, gap) if join > 0 and written == "crowd" else None
    front = np.zeros((int(H * 4) + 2, int(W * 4) + 2), bool); rear = front.copy(); out = []; done = 0
    for i in range(int(p["foldings"])):
        clean_now = 1 - front.mean()
        if clean_now <= white + .04: break
        best = None
        barest = None
        for t in range(12):                                           # a few ways to fold; keep the one that leaves the white most in one piece
            r = rg([seed, i, t]); S = folds(r, W, H, nf, wide, (1 if (nf == 0 or r.random() < .5) else 0) + t // 4, lean, spread); S = _turned(S, r.uniform(0, 2 * np.pi) if spread > 1 else r.normal(0, .15)); pk = _wide(Packet(S, 4), least); f, b = pk.faces(W, H)
            f = f | b if p["side"] == "both" else (b if p["side"] == "back" else f); f = _opened(f & ~front, least * 2) ; left = 1 - (front | f).mean()
            if barest is None or left > barest[0]: barest = (left, r, pk, f, b)
            if left < white - .02: continue
            lab, n = label(~(front | f)[::2, ::2]); big = np.bincount(lab.ravel())[1:].max() / max(1, (lab > 0).sum()) if n else 1.; score = big - abs(left - max(white, clean_now - .45)) * .8 + .5 * (f & ~front).mean()
            if best is None or score > best[0]: best = (score, r, pk, f, b)
            if t >= 4 and best is not None: break
        if best is None and done == 0: best = barest                  # never a blank sheet: the first folding is taken as bare as it comes
        if best is None: break
        _, r, pk, f, b = best; s = 1 + grow * done; w, h = pk.hi - pk.lo
        if written == "crowd": L = crowd_rows(seed + 31 * i, pk, mark * s, gap * s, .75, field=G, join=join, act=acts[done % len(acts)])
        else: L = [q + pk.lo for q in strokes_until(seed + 31 * i, w, h, gap=4.4 * s * (1 + .5 * (done % len(acts))), bend=.012 * (1 if done % 2 == 0 else -1.6), reach=60 * s)[0] if q is not None and len(q) > 1]
        for q, up in lay(pk, L, r, lift):
            if (up and p["side"] == "back") or (not up and p["side"] == "front"): continue
            out += [dict(p=z, c=INK if up else RED, w=.3) for z in clean(q, ~f)]
        front |= f; rear |= f; done += 1                                   # one sheet: what is taken is taken, whichever side took it
    return out, (W, H)


def main(gen=generate, tag="surface_gen", params=PARAMS):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--count", type=int, default=1); ap.add_argument("--set", action="append", default=[]); ap.add_argument("--tag", default="")
    a = ap.parse_args(); k = {}
    for s in a.set:
        n, v = s.split("="); d = params[n]["default"]; k[n] = v if isinstance(d, str) else type(d)(float(v))
    for s in range(a.seed, a.seed + a.count):
        try:
            st, size = gen(s, **k); st = finish(st, *size) if st else st; save(T, f"f-{tag}{a.tag}-s{s}", st, size=size, seed=s, params=k, pen=.32); print(f"f-{tag}{a.tag}-s{s}", len(st), flush=True)
        except FileExistsError: print("exists", s)


if __name__ == "__main__": main()
