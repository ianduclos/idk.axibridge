"""exceptions2: the Act of Release, built literally (Fable, builder).

Article by article. The Body is a set of sample points; a turn is the Body's sweep about the pen (computed once
per Person with the carried sweep, since Body and Habit are for life); contiguity is a table that says, for every
half-millimetre of the open sheet, which other half-millimetres lie with it in the packet (the carried fold).

Guesses made in good faith where the Act is silent are marked PETITION n; they are listed in talk.md.
"""
import math
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import MultiPoint, Point, Polygon, box
from shapely.ops import unary_union
from shapely import contains_xy
from skimage.graph import MCP_Geometric

sys.path.insert(0, str(Path(__file__).parent))
from exceptions2_f_sweep import R as RotM, ap, sweep, polys  # noqa: E402
from exceptions2_fold import Folded  # noqa: E402

W, H = 300.0, 218.0
CELL = 0.5
NX, NY = int(W / CELL), int(H / CELL)
N = NX * NY
PACE = 1.0
_g = np.arange(-14, 14.01, 1.0)
DISC = np.array([(x, y) for x in _g for y in _g if 0 < math.hypot(x, y) <= 14])
DISC = DISC[np.argsort(np.hypot(*DISC.T), kind='stable')]
DISC_R = np.hypot(*DISC.T)


def cells(p):
    """open-sheet points (k,2) -> flat cell index, N (a dummy) when off the sheet"""
    p = np.atleast_2d(p)
    ix = np.floor(p[:, 0] / CELL).astype(np.int64)
    iy = np.floor(p[:, 1] / CELL).astype(np.int64)
    ok = (ix >= 0) & (ix < NX) & (iy >= 0) & (iy < NY)
    return np.where(ok, iy * NX + ix, N), ok


def inside_convex(P, q, eps=1e-6):
    d = np.roll(P, -1, 0) - P
    z = d[None, :, 0] * (q[:, None, 1] - P[None, :, 1]) - d[None, :, 1] * (q[:, None, 0] - P[None, :, 0])
    return (z >= -eps).all(1) | (z <= eps).all(1)


class Ground:
    """The sheet as the Act sees it: ink, closed ground, and what lies with what."""

    def __init__(self, creases):
        self.fold = Folded(W, H, creases)
        ys, xs = np.mgrid[0:NY, 0:NX]
        C = np.c_[(xs.ravel() + 0.5) * CELL, (ys.ravel() + 0.5) * CELL]
        S = self.fold.S
        Q = np.zeros((N, 2))
        got = np.zeros(N, bool)
        for Pp, M, t, _ in S:
            q = (C - t) @ M
            m = inside_convex(Pp, q) & ~got
            Q[m] = q[m]
            got |= m
        UU = np.full((len(S), N), N, np.int64)
        for j, (Pp, M, t, _) in enumerate(S):
            m = inside_convex(Pp, Q) & got
            o = Q[m] @ M.T + t
            idx, ok = cells(o)
            UU[j, np.flatnonzero(m)] = idx
        self.UU = UU
        self.ink = np.zeros(N + 1, bool)       # ink on the open sheet
        self.closed = np.zeros(N + 1, bool)    # closed ground on the open sheet
        self.forbid = np.zeros(N + 1, bool)    # ink or closed ground at this place or at any place lying with it

    def block(self, idx):
        idx = idx[idx < N]
        if len(idx):
            self.forbid[self.UU[:, idx].ravel()] = True
            self.forbid[N] = False

    def lay(self, idx):
        self.ink[idx] = True
        self.ink[N] = False
        self.block(idx)

    def close(self, start, measure, extra_ink):
        """Article 6. Nearest first, by ways that cross no ink, until the measure (mm2) is met."""
        ink = self.ink[:N].copy()
        if len(extra_ink):
            e = extra_ink[extra_ink < N]
            ink[e] = True
        cost = np.where(ink, -1.0, 1.0).reshape(NY, NX)
        sx, sy = int(start[0] / CELL), int(start[1] / CELL)
        sx, sy = min(max(sx, 1), NX - 2), min(max(sy, 1), NY - 2)
        cost[sy - 1:sy + 2, sx - 1:sx + 2] = 1.0          # the Released stands on its own ink; it may step off it
        d, _ = MCP_Geometric(cost, fully_connected=True).find_costs([(sy, sx)])
        d = d.ravel()
        cand = np.flatnonzero(np.isfinite(d) & ~ink & ~self.closed[:N])   # PETITION 5: ground already closed is not counted twice
        need = int(measure / (CELL * CELL))
        if need < len(cand):
            cand = cand[np.argpartition(d[cand], need)[:need]] if need > 0 else cand[:0]
        self.closed[cand] = True
        self.block(cand)
        return len(cand) * CELL * CELL


def stamp(a, b):
    """cells inked by the pen going from a to b: a line three cells wide"""
    n = max(2, int(np.hypot(*(b - a)) / (CELL * 0.5)) + 1)
    p = a + (b - a) * np.linspace(0, 1, n)[:, None]
    o = np.array([(dx, dy) for dx in (-CELL, 0, CELL) for dy in (-CELL, 0, CELL)])
    q = (p[:, None, :] + o[None]).reshape(-1, 2)
    return np.unique(cells(q)[0])


# ---------------------------------------------------------------- Persons
def make_body(rng, v):
    """Article 1. Returns the Body in its own frame: pen at the origin, heading along +x."""
    kind = v.get("body") or str(rng.choice(["plate", "plate", "plate", "ell", "wedge", "notch", "needle"]))
    giant = bool(v.get("giant", rng.random() < 0.1))          # 1a: one in ten under the old measure
    if giant:
        L = rng.uniform(8, 70)
        wd = rng.uniform(2, min(25, L))
    else:
        L = float(np.exp(rng.uniform(math.log(4), math.log(30))))
        wd = float(np.exp(rng.uniform(math.log(1), math.log(min(9, L)))))
    if kind == "needle":
        L, wd = rng.uniform(52, 70), rng.uniform(2, 3.2)
    if "length" in v:
        L = float(v["length"])
    if "width" in v:
        wd = float(v["width"])
    wd = min(wd, L)
    b = box(-L / 2, -wd / 2, L / 2, wd / 2)
    if kind == "ell":
        b = b.difference(box(-L / 2 - 1, -wd / 2 - 1, L * rng.uniform(-0.1, 0.25), wd * rng.uniform(-0.2, 0.2)))
    elif kind == "wedge":
        b = Polygon([(-L / 2, -wd / 2), (L / 2, -wd / 2 + wd * rng.uniform(0.3, 0.9)), (L / 2, wd / 2), (-L / 2, wd / 2)])
    elif kind == "notch":
        nx = rng.uniform(-0.3, 0.3) * L
        b = b.difference(box(nx - L * 0.12, -wd * rng.uniform(0.05, 0.3), nx + L * 0.12, wd))
    b = max(polys(b), key=lambda g: g.area)
    place = v.get("pen") or str(rng.choice(["front", "corner", "rear", "inside", "middle", "outside"], p=[0.33, 0.25, 0.15, 0.16, 0.04, 0.07]))
    sd = rng.choice([-1, 1])
    if place == "front":
        pen = (L / 2, rng.uniform(-0.3, 0.3) * wd)
    elif place == "corner":
        pen = (rng.choice([-1, 1]) * L / 2, sd * wd / 2)
    elif place == "rear":
        pen = (-L / 2, rng.uniform(-0.4, 0.4) * wd)
    elif place == "middle":
        pen = (0.0, 0.0)
    elif place == "outside":
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(0.15, 0.6) * L
        pen = (math.cos(a) * (L / 2 + r), math.sin(a) * (wd / 2 + r))
    else:
        pen = (rng.uniform(-0.5, 0.5) * L, rng.uniform(-0.5, 0.5) * wd)
    skew = v.get("skew")
    if skew is None:
        skew = float(rng.choice([0.0, 0.0, 0.0, 90.0, rng.uniform(0, 180)]))
    M = RotM(float(skew)) @ np.array([[1, 0, -pen[0]], [0, 1, -pen[1]], [0, 0, 1.0]])
    return ap(b, M), L, wd, dict(kind=kind, pen=place, skew=round(float(skew), 1), length=round(L, 1), width=round(wd, 1))


def lattice(g, step=1.0):
    x0, y0, x1, y1 = g.bounds
    xs = np.arange(x0, x1 + step, step)
    ys = np.arange(y0, y1 + step, step)
    X, Y = np.meshgrid(xs, ys)
    m = contains_xy(g, X.ravel(), Y.ravel())
    pts = [np.c_[X.ravel()[m], Y.ravel()[m]]]
    for pg in polys(g):
        for ring in [pg.exterior, *pg.interiors]:
            n = max(4, int(ring.length / (step * 0.6)))
            pts.append(np.array([ring.interpolate(i / n, normalized=True).coords[0] for i in range(n)]))
    return np.vstack(pts)


class Person:
    def __init__(self, rng, v, k):
        self.k = k
        self.body, self.L, self.wd, self.desc = make_body(rng, v)
        self.habit = float(v["habit"]) if "habit" in v else rng.uniform(35, 170)
        self.hand = {"left": -1, "right": 1}[v["hand"]] if "hand" in v else int(rng.choice([-1, 1]))
        self.due0 = float(v["due"]) if "due" in v else float(np.exp(rng.uniform(math.log(800), math.log(9000))))
        self.dom = np.array([rng.uniform(0, W), rng.uniform(0, H)])
        ra = np.random.default_rng([int(rng.integers(1 << 30)), 7])
        self.appeals = int(v["appeals"]) if "appeals" in v else int(ra.integers(0, 61))     # 2a
        self.beside = float(ra.uniform(0.3, 1.1)) * int(ra.choice([-1, 1]))
        rb = np.random.default_rng([int(ra.integers(1 << 30)), 8])
        self.back = v.get("back") or str(rb.choice(["on", "beside", "drift"]))          # 2d: fixed for life, by lot
        self.drift = float(rb.uniform(2, 7)) / 100.0 * (1 if self.beside > 0 else -1)
        self.first = float(v["appeal_first"]) if "appeal_first" in v else float(rb.uniform(3, 20))   # 2e: the ladder is its own
        self.growth = float(rb.uniform(1.25, 2.4))
        self.shake_rng = ra
        self.lots = rng.uniform(0, 1, (60, 3))           # places of entry, drawn before anything is known
        self.skew = self.desc["skew"]
        self.fit()
        self.desc.update(habit=round(self.habit, 1), hand="right" if self.hand > 0 else "left", due=round(self.due0),
                         domicile=[round(float(x), 1) for x in self.dom])


def _person_fit(self):
    self.pts = lattice(self.body)
    n = max(2, int(self.habit / 2))        # the turn: everything the Body covers in turning by its Habit about the pen
    Ms = [RotM(self.hand * self.habit * i / n) for i in range(n + 1)]
    try:
        turn = sweep(self.body, Ms, exact=True)
    except Exception:                      # a degenerate sliver in the exact sweep: fall back to many resting places
        Ms = [RotM(self.hand * self.habit * i / (8 * n)) for i in range(8 * n + 1)]
        turn = unary_union([ap(self.body, M).buffer(0.05) for M in Ms])
    self.turn_pts = lattice(turn)


def _person_wear(self):
    """2c: a tenth of its length and a tenth of its width, never below 2 by 0.6; the pen stays where it is fixed."""
    fx = max(min(2.0, self.L), self.L * 0.9) / self.L
    fy = max(min(0.6, self.wd), self.wd * 0.9) / self.wd
    if fx >= 1 and fy >= 1:
        return
    M = RotM(self.skew) @ np.diag([fx, fy, 1.0]) @ RotM(-self.skew)
    self.body = ap(self.body, M)
    self.L, self.wd = self.L * fx, self.wd * fy
    self.fit()


Person.fit = _person_fit
Person.wear = _person_wear


def rot(pts, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return pts @ np.array([[c, s], [-s, c]])


def wrap(a):
    return (a + 180.0) % 360.0 - 180.0


class Sheet:
    def __init__(self, seed, v, clinamen_at=None):
        self.seed, self.v = seed, v
        rf = np.random.default_rng([seed, 1])
        nf = int(v["folds"]) if v.get("folds", -1) >= 0 else int(rf.integers(1, 4))
        lots = [(rf.uniform(0, math.pi), rf.uniform(0.25, 0.5)) for _ in range(3)]   # all three drawn, so fewer folds are the same folds
        self.creases = lots[:nf]
        self.G = Ground(self.creases)
        self.strokes = []
        self.paces = 0
        self.clin = clinamen_at
        rc = np.random.default_rng([seed, 3])
        self.clin_sign = int(rc.choice([-1, 1]))
        self.record = []
        self.afraid = self.steps = 0
        self.most_paid = 0.0
        self.spare = 0.0
        self.P, self.pnow, self.grace = None, 1e9, None
        self.own = np.full(N + 1, np.nan)
        self.clin_done = None

    # --- one life
    def free(self, P, idx, pnow, grace):
        """is the Body, lying on these cells, over nothing it answers for?"""
        if self.G.forbid[idx].any():
            return False
        val = self.own[idx]
        m = np.isfinite(val)
        if not m.any():
            return True
        val = val[m]
        fr = val > pnow - P.L
        if grace is not None:
            fr |= np.abs(val - grace) <= P.L
        return bool(fr.all())

    def clear(self, pts_local, pos, h):
        p = rot(pts_local, h) + pos
        idx, ok = cells(p)
        if not ok.all():
            return False                      # past the edge of the sheet
        return self.free(self.P, idx, self.pnow, self.grace)

    def pen_ok(self, pos):
        return 0 <= pos[0] < W and 0 <= pos[1] < H       # ruled lawful: the pen does not leave the sheet

    def can_walk(self, P, pos, h, n):
        u = np.array([math.cos(math.radians(h)), math.sin(math.radians(h))])
        for i in range(1, n + 1):
            q = pos + u * PACE * i
            if not (self.pen_ok(q) and self.clear(P.pts, q, h)):
                return False
        return True

    def habit_at(self, P, pos, h, skip=()):
        """Article 2: the first multiple of the Habit, one to seven, that is lawful here. None if none."""
        hh = h
        for k in range(1, 8):
            if k not in skip and self.clear(P.turn_pts, pos, hh) and self.can_walk(P, pos, hh + P.hand * P.habit, 5):
                return k
            hh += P.hand * P.habit
        return None

    def fear(self, pos):
        """Article 10: how far the nearest thing that could stop it is, up to 14."""
        idx, ok = cells(pos + DISC)
        bad = ~ok | self.G.forbid[idx]
        val = self.own[idx]
        m = np.isfinite(val)
        if m.any():
            fr = val > self.pnow - max(self.P.L, self.spare)        # 10a: its own line frightens it only once it is 60 mm old
            if self.grace is not None:
                fr |= np.abs(val - self.grace) <= max(self.P.L, self.spare)
            bad |= m & ~fr
        return float(DISC_R[np.argmax(bad)]) if bad.any() else 14.0

    def ink_own(self, a, b, pval):
        c = stamp(a, b)
        c = c[c < N]
        self.owncells.append(c)
        self.own[self.G.UU[:, c].ravel()] = pval
        self.own[N] = np.nan

    def live(self, P, due):
        G = self.G
        v = self.v
        self.P, self.pnow, self.grace = P, 0.0, None
        self.own = np.full(N + 1, np.nan)
        self.owncells = []
        pos = h = None
        for lx, ly, lh in P.lots:            # Article 8: a place where the Body fits and can walk twice its own length
            p0, h0 = np.array([lx * W, ly * H]), lh * 360.0
            if self.pen_ok(p0) and self.clear(P.pts, p0, h0) and self.can_walk(P, p0, h0, int(math.ceil(2 * P.L))):
                pos, h = p0, h0
                break
        if pos is None:
            return None
        branch = [[pos.copy(), h, 0.0, set(), h]]       # the way from entry to here: place, heading, Due paid there, Habits taken there
        drawn = [pos.copy()]                        # where the pen actually went
        paid = 0.0
        appeals = P.appeals
        rec = dict(P.desc, k=P.k, back=P.back, due=round(due), entered=[round(float(x), 1) for x in pos], appeals_given=P.appeals)
        released = False
        mercy = np.random.default_rng([self.seed, 5, P.k]).random() < float(v.get("mercy", 0.0))
        sr = P.shake_rng
        sh = dict(a=0.0, b=float(sr.uniform(-1, 1)), at=0.0, span=float(sr.uniform(2, 4)))
        afraid = 0
        steps = 0
        grace_from = 0.0
        self.spare = float(v.get("spare", 60.0))      # PETITION 9: how much more of its own line, beyond the Body's length, does not frighten it
        back_min = P.first                                        # 2b, 2e   # PETITION 10: an Appeal goes back at least this many Body lengths
        tremble = float(v.get("tremble", 1.2))
        reach = float(v.get("reach", 9.0))
        calm = False

        def pen(q, hq, dist):
            """the Body is at q; the pen writes a little to one side of it when the hand is afraid"""
            nonlocal afraid, steps
            sh["at"] += dist
            while sh["at"] > sh["span"]:
                sh["at"] -= sh["span"]
                sh["a"], sh["b"], sh["span"] = sh["b"], float(sr.uniform(-1, 1)), float(sr.uniform(2, 4))
            d = reach if calm else self.fear(q)
            steps += 1
            if d >= reach:
                return q.copy()
            afraid += 1
            w_ = 0.5 - 0.5 * math.cos(math.pi * sh["at"] / sh["span"])
            off = tremble * (1 - d / reach) * (sh["a"] + (sh["b"] - sh["a"]) * w_)
            return q + off * np.array([-math.sin(math.radians(hq)), math.cos(math.radians(hq))])

        while paid < due and len(drawn) < 60000:
            self.pnow = paid
            if self.grace is not None and paid - grace_from > P.L:
                self.grace = None
            f = paid / due                    # Article 3, 3a
            rate = float(v.get("homesick", 2.0)) * min(1.0, f / 0.5)
            to = P.dom - pos
            bend = float(np.clip(wrap(math.degrees(math.atan2(to[1], to[0])) - h), -rate, rate)) if rate > 0 else 0.0
            ht = h + bend
            q = pos + PACE * np.array([math.cos(math.radians(ht)), math.sin(math.radians(ht))])
            arrive = np.hypot(*(q - P.dom)) < 3.0          # ruled lawful: three mm is not arriving
            if self.pen_ok(q) and not arrive and self.clear(P.pts, q, ht):
                pos, h = q, ht
                paid += PACE
                self.paces += 1
                d_ = pen(pos, h, PACE)
                self.ink_own(drawn[-1], d_, paid)
                drawn.append(d_)
                if self.clin is not None and self.paces == self.clin:       # Article 9
                    h += 11.0 * self.clin_sign
                    self.clin_done = P.k
                branch.append([pos.copy(), h, paid, set(), h])
                continue
            k = None if mercy else self.habit_at(P, pos, h)
            if k is not None:
                branch[-1][3].add(k)
                h = h + k * P.hand * P.habit
                branch[-1][1] = h
                continue
            # exhausted. Article 2a: the Appeal
            found = None
            if appeals > 0 and not mercy and paid - branch[0][2] >= back_min:
                save = (self.pnow, self.grace)
                for i in range(len(branch) - 2, -1, -1):
                    bp, bh_, bpaid, taken, h_in = branch[i]
                    if paid - bpaid < back_min:
                        continue
                    self.pnow, self.grace = -1e9, bpaid
                    kk = self.habit_at(P, bp, h_in, skip=taken)
                    if kk is not None:
                        found = (i, kk, h_in)
                        break
                self.pnow, self.grace = save
            if found is None:
                released = True
                break
            i, kk, h_in = found
            appeals -= 1
            back_min = P.growth * max(back_min, paid - branch[i][2])    # PETITION 14: 1.6 times as far as it actually went back
            calm = True
            back = branch[i:][::-1]
            gone = 0.0
            off = 0.0
            self.pnow, self.grace = -1e9, None                        # going back, it is not answerable for its own line
            for (bp, bh_, bpaid, _, _), (bq, _, _, _, _) in zip(back[1:], back[:-1]):
                dvec = bq - bp
                dl = float(np.hypot(*dvec))
                n_ = np.array([-dvec[1], dvec[0]]) / (dl + 1e-12)
                gone += dl
                if P.back == "on":
                    off = 0.0
                elif P.back == "beside":
                    off = P.beside
                else:                                                 # 2d: it drifts, but never over other ink or closed ground
                    want = P.drift * gone
                    c_, ok_ = cells(bp + n_ * want)
                    off = want if (ok_[0] and not G.forbid[c_[0]]) else off
                    c_, ok_ = cells(bp + n_ * off)
                    if not (ok_[0] and not G.forbid[c_[0]]):
                        off = 0.0
                d_ = pen(bp + n_ * off, bh_, dl)
                self.ink_own(drawn[-1], d_, bpaid)
                drawn.append(d_)
            # setting out again, it starts from where it is
            here = drawn[-1].copy()
            self.pnow, self.grace = -1e9, branch[i][2]
            if P.back == "drift" and self.pen_ok(here) and self.habit_at(P, here, h_in, skip=branch[i][3] - {0}) == kk:
                branch[i][0] = here
            calm = False
            P.wear()                                               # 2c
            del branch[i + 1:]
            pos = branch[i][0].copy()
            if np.hypot(*(pos - drawn[-1])) > 1e-9:
                self.ink_own(drawn[-1], pos, branch[i][2])
                drawn.append(pos.copy())
            branch[i][3].add(kk)
            h = h_in + kk * P.hand * P.habit
            branch[i][1] = h
            self.grace, grace_from = branch[i][2], paid
            rec["appeals_made"] = rec.get("appeals_made", 0) + 1
        self.pnow, self.grace = 1e9, None
        G.lay(np.unique(np.concatenate(self.owncells)) if self.owncells else np.empty(0, np.int64))
        self.own = np.full(N + 1, np.nan)
        rec["paid"] = round(paid)
        rec["afraid_share"] = round(afraid / max(1, steps), 2)
        self.afraid += afraid
        self.steps += steps
        self.strokes.append(np.array(drawn))
        forgiven = 0.0
        granted = released and paid > self.most_paid               # 5a: Release is a grant
        if released:                                               # 5b: measured only against those who were stuck
            self.most_paid = max(self.most_paid, paid)
        rec["body_at_end"] = [round(P.L, 1), round(P.wd, 1)]
        if released:
            forgiven = min(paid, due - paid)                         # 6a, 7a
            rec["released_at"] = [round(float(x), 1) for x in pos]
            rec["closed"] = round(G.close(pos, forgiven * P.wd, np.empty(0, np.int64)))
            if granted:
                self.go_home(P, pos, h, rec)
            else:
                rec["detained"] = True
                del rec["released_at"]
                rec["stopped_at"] = [round(float(x), 1) for x in pos]
            if mercy:
                rec["offence"] = "Mercy"
                forgiven *= 2
        if np.hypot(*np.ptp(np.array(drawn), axis=0)) < P.L:
            rec["offence"] = "Loitering"
        self.record.append(rec)
        return forgiven

    def go_home(self, P, pos, h, rec):
        """Article 5: the shortest way in the packet, wherever that lies on the open sheet."""
        G, F = self.G, self.G.fold
        i, a = F._leaf(pos)
        j, b = F._leaf(P.dom)
        if i < 0 or j < 0:
            return
        n = max(2, int(np.hypot(*(b - a)) / 0.25) + 1)
        line = a + (b - a) * np.linspace(0, 1, n)[:, None]
        cur = i
        piece = [pos.copy()]
        pieces = []
        last_dir = None
        for q in line[1:]:
            Pp, M, t, _ = F.S[cur]
            if not inside_convex(Pp, q[None])[0]:
                inl = [k for k, (Pk, _, _, _) in enumerate(F.S) if inside_convex(Pk, q[None])[0]]
                if inl:                        # the line passes to another leaf; it may break here
                    cur = j if j in inl else inl[0]
                    pieces.append(np.array(piece))
                    piece = []
                    Pp, M, t, _ = F.S[cur]
            o = M @ q + t
            piece.append(o)
        if cur != j:
            pieces.append(np.array(piece))
            piece = [P.dom.copy()]
            cur = j
        M = F.S[cur][1]
        d = M @ (b - a)
        hd = math.degrees(math.atan2(d[1], d[0])) if np.hypot(*d) > 1e-9 else h
        # the way home is inked, except its last Body-length, which is the Person's own recent ink (Article 2, last sentence)
        pos = np.array(piece[-1]) if len(piece) else P.dom.copy()
        allp = pieces + [np.array(piece)]
        held, back = [], 0.0
        for pc in allp[::-1]:
            for u, w_ in zip(pc[-2::-1], pc[:0:-1]):
                c = stamp(u, w_)
                if back < P.L:
                    held.append(c)
                else:
                    G.lay(c)
                back += float(np.hypot(*(w_ - u)))
        # Article 5: one more walk under Article 2, in the first direction it can. PETITION 6: the directions tried are
        # the one it arrived in, then that plus its Habit, and so on, eight in all
        walked = 0
        tail = [pos.copy()]
        for k in range(8):
            hk = hd + k * P.hand * P.habit
            u = np.array([math.cos(math.radians(hk)), math.sin(math.radians(hk))])
            q = pos + u * PACE
            while self.pen_ok(q) and self.clear(P.pts, q, hk) and walked < 2000:
                tail.append(q.copy())
                q = q + u * PACE
                walked += 1
            if walked:
                break
        for c in held:
            G.lay(c)
        for u_, w_ in zip(tail[:-1], tail[1:]):
            G.lay(stamp(u_, w_))
        piece = list(piece) + tail[1:]
        pieces.append(np.array(piece))
        # the life so far ends in the first piece; the others are the same line after its lawful breaks
        if len(pieces[0]) > 1:
            self.strokes[-1] = np.vstack([self.strokes[-1], pieces[0][1:]])
        for pc in pieces[1:]:
            if len(pc) > 1:
                self.strokes.append(pc)
        rec["breaks"] = len(pieces) - 1
        rec["last_walk"] = walked

    def run(self):
        v = self.v
        limit = int(v.get("persons", 0)) or int(np.random.default_rng([self.seed, 4]).integers(1, 15))   # 8a
        carry = 0.0
        misses = 0
        k = 0
        while k < limit and misses < 3:
            P = Person(np.random.default_rng([self.seed, 2, k]), v if (k == 0 or not v.get("first_only")) else {}, k)
            got = self.live(P, P.due0 + carry)
            k += 1
            if got is None:
                misses += 1
                self.record.append(dict(P.desc, k=P.k, offence=None, entered=None))
                continue
            misses = 0
            carry = got                        # Article 7
        self.in_order = misses >= 3
        return self


def act(seed, **v):
    """Two readings of the same sheet: the first only to learn how long the sheet lasts, so that the pace of the
    clinamen can be drawn by lot from the whole of it. Up to that pace both readings are the same sheet."""
    a = Sheet(seed, v).run()
    if a.paces < 2:
        return a
    at = int(np.random.default_rng([seed, 3, 1]).integers(1, a.paces + 1))
    return Sheet(seed, v, clinamen_at=at).run()
