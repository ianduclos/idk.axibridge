"""surface2, Opus as maker: requests 12 to 17.

The baseline is no longer innocent. Each row takes its WAY from the row above and its WRITING from whoever lay nearest while
the sheet was crumpled. A bad landing after a reach moves the row, and the rows below ride over it. How tall and wide an act is
depends on the room that is really left there. A throw teaches: the hand stays a little too long and too flat for a while.

    .local/gesture/.venv/bin/python tools/matter/surface2_o_1.py tag=a-1,seed=1,rows=40 ...
"""
import sys, time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import ink
from surface2_f_1 import act, pen, W, H, T, rg
from surface2_f_2 import Crumple, Flat, misread, clip, OVER
from surface2_hand import carry, swap

N = 48
U = np.linspace(0, 1, N)
THROW = np.c_[U, -.42 * np.sin(np.pi * U)]          # what is left of any act when the arm is at full length


def tilt(sp, P):
    a = sp.pos(P + [2, 0]) - sp.pos(P - [2, 0]); b = sp.pos(P + [0, 2]) - sp.pos(P - [0, 2]); n = np.cross(a, b); return 1 - np.abs(n[:, 2]) / np.maximum(np.linalg.norm(n, axis=1), 1e-9)


def pin_ends(q):
    u = U[:, None]; return q - (q[0] * (1 - u) + (q[-1] - [1, 0]) * u)


def write(seed=1, rows=40, kind="e", amount=.1, pinches=4, reach=5., wrong=1., pay=1., learn=1., way=0., apart=1., both=1, last=0., where="crumple", fan=0., ground=.25, keep=None):
    """rows: rows if all were as high as the first. last: height of the last row as a share of the first (0: same). fan: the right end of a row
    has that much less room than the left. ground: how far the paper must be off the table before the hand has to reach. keep: a list that receives every act (x, y, w, h, shape, position then)."""
    r = rg(seed); sp = Flat() if where == "flat" else Crumple(r, amount, pinches); X = np.arange(-OVER - 30, W + OVER + 31, 1.); h0 = (H + 2 * OVER) / rows
    top = -OVER * np.ones(len(X)); prev = top.copy(); ideal = top.copy(); habit = act(kind, N); C, G, Fc, LZ = np.empty((60000, 3)), [], [], []; last_row = []; out = []; nerve = 0.; j = 0
    slope = 1 - fan * np.clip(X / W, 0, 1)
    while prev.min() < H + 2 and j < 400:
        done = np.clip((ideal.mean() + OVER) / (H + 2 * OVER), 0, 1); hh = h0 * ((1 - done) + done * last if last else 1.) * slope
        ideal = ideal + hh; E = prev + hh - ideal                                     # what this row inherits from the row above
        rtl = both and j % 2 == 1; nerve = .7 * nerve + r.normal() * .09
        if way:                                                                       # the way itself is misread: chased by an arm with weight
            k = np.clip((tilt(sp, np.c_[X, prev + hh]) - .06) / .22, 0, 1) * way; e2 = E.copy(); v = 0.; s = 0.; idx = range(len(X)) if not rtl else range(len(X) - 1, -1, -1)
            for i in idx:
                want = E[i]; v = v * .955 + .0042 * (want - s) + k[i] * .0022 * hh[i] * (1 if not rtl else -1); s = s + v; g = min(1., k[i] * 1.5); s = s * g + want * (1 - g) if g < 1 else s; v *= g if g < 1 else 1; e2[i] = s
            E = e2
        E = np.clip(E * (.985 if pay or way else 0), -2.6 * hh, 2.6 * hh); base = ideal + E; base = np.clip(base, prev + .3 * hh, prev + 2.4 * hh)
        x = -OVER - r.uniform(0, hh[0]) if not rtl else W + OVER + r.uniform(0, hh[-1]); sg = -1 if rtl else 1; cram = 0.; off = 0.; lz = 0.; run = 0.; parts = []; kx, ky = [], []; now = []
        while (x < W + OVER) if not rtl else (x > -OVER):
            iv = lambda f, q: float(np.interp(q, X, f)); h = iv(hh, x); y = iv(base, x) + off; room = np.clip(y - iv(prev, x), .3 * h, 2.2 * h); w = (.45 * h + .55 * room) * 1.12
            c = np.array([[x + sg * w / 2, y - room / 2]]); a = float(sp.lift(c)[0]) + nerve * (reach > 0); a = np.clip((a - ground) / (1 - ground), 0, 1); st = 1 + reach * a * r.uniform(.75, 1.25); d = 0.
            if st > 1.3: ww = w * st; hf = max(.25, st ** -.55); cram = min(1., cram + .4 * (st - 1)); run += ww - w
            else:
                if run > 3 * h and pay: d = pay * h * np.clip(run / (9 * h), .25, 1.1) * r.choice([1, 1, -1]) * r.uniform(.7, 1.1)   # it lands too low, or too high
                run = 0.; ww = w * (1 - .6 * cram) * (1 + .75 * lz); hf = (1 + .3 * cram) * (1 - .45 * lz); cram *= .55
            cen = np.array([[x + sg * ww / 2, y - room / 2]]); p3 = sp.pos(cen)[0]; s = float(np.clip(sp.bend(cen)[0] * wrong, 0, 1)); f = float(sp.face(cen)[0])
            if not G: near = up = habit; lm = 0.
            else:
                dd = C[:len(G)] - p3; i = int(np.argmin(np.einsum('ij,ij->i', dd, dd) * (1 + .3 * r.random(len(G))) ** 2)); near = G[i]; lm = LZ[i]
                if Fc[i] * f < 0: near = np.c_[1 - near[::-1, 0], near[::-1, 1]]
                up = min(last_row, key=lambda t: abs(t[0] - cen[0, 0]))[1] if last_row else near
            q = near if apart <= 0 or near is up else pin_ends(swap(up, near, np.full(N, 1.), sig=5) * apart + near * (1 - apart))
            q = misread(q, s, .4, .5); q[:, 1] = np.clip(q[:, 1], -1.25, .45); C[len(G)] = p3; G.append(q); Fc.append(f)
            lz = np.clip(.5 * .975 * lz + .5 * .975 * lm + learn * .07 * max(0, st - 1.3), 0, .9) if learn else 0.; LZ.append(lz)
            b = np.clip((st - 1.1) / 1.3, 0, 1); b = max(b, .55 * lz); z = q * (1 - b) + THROW * b                # an act pulled long opens into one stroke
            x2 = x + sg * ww; off2 = off + d; now.append((x + sg * ww / 2, q)); uu = U if not rtl else 1 - U; xl = min(x, x2)
            gx = xl + U * ww; gy = np.interp(gx, X, base) + off + (off2 - off) * (uu if d else 0)
            parts.append((gx, gy, np.c_[(z[:, 0] - U) * ww, z[:, 1] * room * .8 * hf], np.full(N, min(1., .5 * cram * (st <= 1.3)))))
            if keep is not None: keep.append(dict(j=j, x=xl, y=gy, w=ww, h=room * .8 * hf, q=q, z=z, p=p3, c=cen[0]))
            kx += [x, x2]; ky += [off, off2]; off = off2 * (.93 if not d else 1.); x = x2
        if rtl: parts = parts[::-1]
        g = np.c_[np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])]; keepi = np.r_[True, np.diff(g[:, 0]) > 1e-6]
        from scipy.ndimage import gaussian_filter1d as gf
        g = g[keepi]; gx = np.arange(g[0, 0], g[-1, 0], .25); gy = gf(np.interp(gx, g[:, 0], g[:, 1]), 4 * .75 * float(hh.mean())); g[:, 1] = np.interp(g[:, 0], gx, gy)   # an arm has weight: a bad landing is felt before it happens
        hand = np.vstack([p[2] for p in parts])[keepi]; hd = np.concatenate([p[3] for p in parts])[keepi]; hm = float(hh.mean())
        out += clip(pen(carry(g, hand), hd, lo=max(.1, min(.18, hm * .03)), hi=max(.25, min(.6, hm * .08)), step=min(.3, hm * .04)))
        prev = np.maximum(np.interp(X, gx, gy, left=gy[0], right=gy[-1]), prev + .15 * hh) if (pay or way) else ideal.copy(); last_row = now; j += 1
    print("   rows", j, "acts", len(G), flush=True); return out


def twice(seed=1, share=.07, colour="#205EA6", **kw):
    """15. Written; crumpled another way; read again. The second pen writes only where what it finds is least like what it would have
    copied there now: 'I don't believe this was me'."""
    A = []; S = write(seed=seed, keep=A, **kw); sp = Crumple(rg(seed + 5000), kw.get("amount", .1), kw.get("pinches", 4)); P = np.array([a["c"] for a in A]); Q = sp.pos(P); F = sp.face(P); D = np.zeros(len(A)); M = []
    from scipy.spatial import cKDTree
    I = cKDTree(Q).query(Q, 9)[1]
    for i in range(len(A)):
        k = [t for t in I[i] if t != i and np.hypot(*(P[t] - P[i])) > 25]; m = A[k[0]]["z"] if k else A[i]["z"]
        if k and F[k[0]] * F[i] < 0: m = np.c_[1 - m[::-1, 0], m[::-1, 1]]
        M.append(m); D[i] = np.sqrt(((m - A[i]["z"]) ** 2).mean()) if k else 0
    ok = (P[:, 0] > 0) & (P[:, 0] < W) & (P[:, 1] > 0) & (P[:, 1] < H); cut = np.quantile(D[ok], 1 - share); run = []; o = sorted(range(len(A)), key=lambda i: (A[i]["j"], A[i]["x"])); out = []
    def flush():
        if run: out.extend(dict(q, c=colour) for q in clip(pen(np.vstack(run), lo=.16, hi=.45)))
        run.clear()
    last = None
    for i in o:
        a = A[i]
        if D[i] < max(cut, 1e-3): flush(); continue
        if last != a["j"]: flush()
        last = a["j"]; run.append(np.c_[a["x"] + M[i][:, 0] * a["w"], a["y"] + M[i][:, 1] * a["h"]])
    flush(); return S + out


def pressed(seed=1, much=1., rows=40, kind="m", amount=.12, pinches=6, **_):
    """16. Every act the same, every place the same. Only the pen knows where the paper had nothing under it: there it goes fast and
    light, and leaves the paper for part of the act; at the table's edge it is pressed."""
    r = rg(seed); sp = Crumple(r, amount, pinches); h = (H + 2 * OVER) / rows; w = h * 1.12; q = act(kind, N); out = []
    for j in range(rows):
        y = -OVER + (j + .92) * h
        for i in range(int((W + 2 * OVER) / w) + 1):
            x = -OVER + i * w; a = float(np.clip((sp.lift([[x + w / 2, y - h / 2]])[0] - .15) / .6, 0, 1)); edge = much * np.exp(-((a - .3) / .16) ** 2); a *= much
            n0 = int(N * .42 * a ** 1.5); p = np.c_[x + q[:, 0] * w, y + q[:, 1] * h * .8][n0 // 3:N - n0 + n0 // 3]
            out += clip(pen(p, lo=.2 - .1 * a + .14 * edge, hi=max(.14, .42 * (1 - .75 * a) + .3 * edge), step=.2))
    return out


def kvs(arg):
    kw = {}
    for q in arg.split(","):
        k, v = q.split("=")
        try: kw[k] = int(v)
        except ValueError:
            try: kw[k] = float(v)
            except ValueError: kw[k] = v
    return kw


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        kw = kvs(arg); tag = kw.pop("tag"); t0 = time.time(); S = dict(write=write, twice=twice, pressed=pressed)[kw.pop('do', 'write')](**kw)
        print(ink.save(T, f"o-{tag}", S, (W, H), seed=kw.get("seed", 1), params=kw).name, len(S), f"{time.time() - t0:.1f}s", flush=True)
