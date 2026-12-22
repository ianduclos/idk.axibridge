"""surface2: a surface written on a sheet that was not flat, and laid flat afterwards.

One act is repeated from edge to edge, and every act is a copy. It takes its way from the row above and its writing from whoever lay
nearest while the sheet was crumpled, which may be far away now. Where the paper was bent the copy is a misreading. Where it was off the
table the hand has to reach, and lands badly; the rows below ride over that. How big an act is depends on the room really left there.

    .local/gesture/.venv/bin/python tools/matter/surface2_gen.py --seed 1 --count 6 --set act=loop --set rows=30
"""
import argparse, sys, time
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d as gf

sys.path.insert(0, str(Path(__file__).parent))
import ink
from surface2_f_1 import act as shape, pen, W, H
from surface2_f_2 import Crumple, misread as copy_wrong, clip, OVER
from surface2_hand import carry, swap

PARAMS = dict(
    act=dict(default="any", choices=["any", "tick", "loop", "arch"], help="the mark that is repeated"),
    rows=dict(default=0, min=0, max=90, help="how many rows the sheet has where nothing disturbs them; 0 lets the seed decide"),
    crumple=dict(default=1., min=0., max=2., help="how badly the sheet was crumpled while it was written"),
    misread=dict(default=1., min=0., max=2., help="how wrong a copy goes where the paper was bent"),
    reach=dict(default=1., min=0., max=2., help="how long the bare strokes are where the paper was off the table"),
    landing=dict(default=1., min=0., max=2., help="how far a bad landing moves the row, and the rows below it"),
    sway=dict(default=1., min=0., max=2., help="how much the way of a row is itself copied wrongly from the row above"),
    foreign=dict(default=1., min=0., max=1., help="how much of the quick writing comes from the neighbour in the crumple instead of the row above"),
    narrow=dict(default="any", choices=["any", "none", "left", "right", "bottom", "top", "inside"], help="where the sheet runs out of room"),
)
N = 48
U = np.linspace(0, 1, N)
THROW = np.c_[U, -.42 * np.sin(np.pi * U)]
KIND = dict(tick="v", loop="e", arch="m")
SIDES = ["right", "inside", "left", "bottom", "top"]


def tilt(sp, P):
    a = sp.pos(P + [2, 0]) - sp.pos(P - [2, 0]); b = sp.pos(P + [0, 2]) - sp.pos(P - [0, 2]); n = np.cross(a, b)
    return 1 - np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)


def generate(seed, **params):
    bad = set(params) - set(PARAMS)
    if bad: raise ValueError(f"unknown: {sorted(bad)}; there are {list(PARAMS)}")
    q = {k: params.get(k, v["default"]) for k, v in PARAMS.items()}
    for k, v in PARAMS.items():
        if "choices" in v and q[k] not in v["choices"]: raise ValueError(f"{k} must be one of {v['choices']}")
        if "min" in v: q[k] = min(max(q[k], v["min"]), v["max"])
    r = np.random.default_rng([seed, 77]); kind = str(r.choice(["tick", "loop", "arch"], p=[.45, .37, .18])); rows = int(round(np.exp(r.uniform(np.log(18), np.log(60)))))
    amount = r.uniform(.08, .15); pinches = int(r.integers(3, 9)); ground = r.choice([r.uniform(.28, .42), r.uniform(.5, .8)]); wrong = r.uniform(.7, 1.); way = r.uniform(.4, 1.2); long = r.uniform(4, 7)
    b4 = np.random.default_rng([seed // 4, 5]); bends = seed % 4 == int(b4.integers(0, 3)); side = SIDES[(seed // 4) % 5] if bends else "none"     # one sheet in four, never the same side twice running
    kind = q["act"] if q["act"] != "any" else kind; rows = int(q["rows"]) or rows; side = q["narrow"] if q["narrow"] != "any" else side
    much = r.uniform(.6, .85); px, py, ps = r.uniform(.25, .75) * W, r.uniform(.25, .7) * H, r.uniform(45, 80)
    if side in ("bottom", "top", "left", "right") and not q["rows"]: rows = min(rows, 34)
    sp = Crumple(r, max(.001, amount * q["crumple"]), int(round(pinches * min(q["crumple"], 1.5)))); X = np.arange(-OVER - 30, W + OVER + 31, 1.); h0 = (H + 2 * OVER) / rows
    LEAST = min(2.7, .62 * h0)                                                                       # mm: with less room than this the hand only draws the line through
    def room_for(y):
        t = np.clip(X / W, 0, 1); v = np.clip(y / H, 0, 1)
        f = dict(none=0 * t, right=t, left=1 - t, bottom=v, top=1 - v, inside=np.exp(-((X - px) ** 2 + (y - py) ** 2) / ps ** 2))[side]; return np.maximum(h0 * (1 - much * f), .85)
    CLOSE = 1.25
    ideal = prev = -OVER * np.ones(len(X)); home = shape(KIND[kind], N); C, G, F = np.empty((90000, 3)), [], []; last = []; out = []; seen = np.full(len(X), -99.); nerve = 0.; j = 0
    while prev.min() < H + 2 and j < 260 and len(G) < 80000:
        hh = gf(room_for(prev), 6); ideal = ideal + hh; E = prev + hh - ideal; rtl = j % 2 == 1; nerve = .7 * nerve + r.normal() * .09; hm = float(hh.mean())
        if way * q["sway"]:                                                           # the way is copied by an arm with weight
            k = np.clip((tilt(sp, np.c_[X, prev + hh]) - .06) / .22, 0, 1) * way * q["sway"]; e2 = E.copy(); v = s = 0.
            for i in (range(len(X)) if not rtl else range(len(X) - 1, -1, -1)):
                v = v * .955 + .0042 * (E[i] - s) + k[i] * .0022 * hh[i] * (-1 if rtl else 1); s += v; g = min(1., k[i] * 1.5); s = s * g + E[i] * (1 - g); v *= g; e2[i] = s
            E = e2
        base = np.clip(ideal + np.clip(E * .985, -2.6 * hh, 2.6 * hh), prev + np.maximum(.3 * hh, .6), prev + 2.4 * hh); sg = -1 if rtl else 1
        x = -OVER - r.uniform(0, hh[0]) if not rtl else W + OVER + r.uniform(0, hh[-1]); cram = off = run = 0.; parts = []; now = []; bare = []
        while (x < W + OVER) if not rtl else (x > -OVER):
            at = lambda f, p: float(f[0] if p <= X[0] else f[-1] if p >= X[-1] else f[int(p - X[0])] * (1 - (p - X[0]) % 1) + f[int(p - X[0]) + 1] * ((p - X[0]) % 1)) if p < X[-1] - 1 else float(f[-1])
            h = at(hh, x); y = at(base, x) + off; room = min(max(y - at(prev, x), .3 * h), 2.2 * h); w = (.45 * h + .55 * room) * 1.12; none = np.clip((LEAST * 1.25 - room) / (LEAST * .5), 0, 1) if h < LEAST * 1.3 else 0.
            a = float(sp.lift([[x + sg * w / 2, y - room / 2]])[0]) + nerve; a = np.clip((a - ground) / (1 - ground), 0, 1) if q["reach"] else 0.; st = 1 + long * q["reach"] * a * r.uniform(.75, 1.25); d = 0.
            stiff = .35 if kind == "arch" else 1.                                      # crammed arches read as grass
            if st > 1.3: ww = w * st; hf = max(.25, st ** -.55); cram = min(1., cram + .4 * (st - 1)); run += ww - w
            else:
                if run > 3 * h: d = q["landing"] * h * np.clip(run / (9 * h), .25, 1.1) * r.choice([1, 1, -1]) * r.uniform(.7, 1.1)
                run = 0.; ww = w * (1 - .6 * cram * stiff); hf = 1 + .3 * cram * (stiff == 1); cram *= .55
            if none > .5: ww = max(ww, 5.)
            if d and parts:                                                            # the arm sinks (or lifts) all along the reach, not at its end
                gx0, gy0, *rest = parts[-1]; t = U[::-1] if rtl else U; parts[-1] = (gx0, gy0 + d * t * t * (3 - 2 * t), *rest); off += d; d = 0.
            cen = np.array([[x + sg * ww / 2, y - room / 2]]); p3 = sp.pos(cen)[0]; s = float(np.clip(sp.bend(cen)[0] * wrong * q["misread"], 0, 1.3)); f = float(sp.face(cen)[0])
            if not G: near = up = home
            else:
                dd = C[:len(G)] - p3; i = int(np.argmin(np.einsum("ij,ij->i", dd, dd) * (1 + .3 * r.random(len(G))) ** 2)); near = G[i]
                if F[i] * f < 0: near = np.c_[1 - near[::-1, 0], near[::-1, 1]]
                up = last[int(np.argmin([abs(t[0] - cen[0, 0]) for t in last]))][1] if last else near
            m = near if near is up else swap(up, near, np.full(N, q["foreign"]), sig=5); u = U[:, None]; m = m - (m[0] * (1 - u) + (m[-1] - [1, 0]) * u)
            m = copy_wrong(m, s, .4, .5); m[:, 1] = np.clip(m[:, 1], -1.25, .45); C[len(G)] = p3; G.append(m); F.append(f)
            b = max(np.clip((st - 1.1) / 1.3, 0, 1), none); z = m * [1, -.85] if kind == "tick" else m        # ticks hang from their line: standing on it they turn into handwriting
            z = z * (1 - b) + THROW * b; hf *= 1 - none; x2 = x + sg * ww; now.append((x + sg * ww / 2, m)); gx = min(x, x2) + U * ww
            parts.append((gx, np.interp(gx, X, base) + off, np.c_[(z[:, 0] - U) * ww * (1 - none), z[:, 1] * room * .8 * hf], np.full(N, min(1., .5 * cram * stiff * (st <= 1.3) * (1 - none)))))
            off *= .93; x = x2; bare += [none > .9] * N
        if rtl: parts = parts[::-1]
        g = np.c_[np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])]; ok = np.r_[True, np.diff(g[:, 0]) > 1e-6]; g = g[ok]
        gx = np.arange(g[0, 0], g[-1, 0], .25); gy = gf(np.interp(gx, g[:, 0], g[:, 1]), 4 * (1.6 if kind == "arch" else .75) * hm); g[:, 1] = np.interp(g[:, 0], gx, gy)
        P = carry(g, np.vstack([p[2] for p in parts])[ok]); hard = np.concatenate([p[3] for p in parts])[ok]; bare = np.array(bare)
        if rtl: bare = bare.reshape(-1, N)[::-1].ravel()
        show = ~(bare[ok] & (g[:, 1] - np.interp(g[:, 0], X, seen) < CLOSE)); show = gf(np.interp(gx, g[:, 0], show.astype(float)), 24) > .5          # lines closer than this turn to grey: leave some out, in long stretches
        cut = np.r_[0, np.flatnonzero(np.diff(show.astype(int))) + 1, len(show)]
        for a0, b0 in zip(cut[:-1], cut[1:]):
            if show[a0]:
                i0, i1 = np.searchsorted(g[:, 0], [gx[a0], gx[b0 - 1]]); i1 += 1
                if i1 - i0 > 3: out += clip(pen(P[i0:i1], hard[i0:i1], lo=max(.1, min(.18, hm * .03)), hi=max(.25, min(.6, hm * .08)), step=min(.3, hm * .04)))
        seen = np.where(np.interp(X, gx, show.astype(float)) > .5, np.interp(X, gx, gy), seen)
        prev = np.maximum(np.interp(X, gx, gy, left=gy[0], right=gy[-1]), prev + np.maximum(.15 * hh, .45)); last = now; j += 1
    generate.said = dict(act=kind, rows=rows, narrow=side, drawn_rows=j, acts=len(G)); return out, (W, H)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, epilog="\n".join(f"  {k}: {v['help']}" for k, v in PARAMS.items()))
    ap.add_argument("--seed", type=int, default=1); ap.add_argument("--count", type=int, default=1); ap.add_argument("--set", action="append", default=[], metavar="name=value"); ap.add_argument("--name", default="o-gen"); a = ap.parse_args(); kw = {}
    for s in a.set:
        k, v = s.split("=", 1); kw[k] = v if k in PARAMS and "choices" in PARAMS[k] else float(v)
    for s in range(a.seed, a.seed + a.count):
        t0 = time.time(); S, size = generate(s, **kw); print(ink.save("surface2", f"{a.name}-{s}", S, size, seed=s, params=dict(kw, seed_chose=generate.said)).name, generate.said, f"{time.time() - t0:.1f}s", flush=True)
