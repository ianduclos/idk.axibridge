"""The Statute of the Round as amended at the first sitting (law.md), built literally.

`Parish(seed, **assessment).round()` walks two or three sides of the sheet in one line,
filing small closed circuits as incidents occur, then crosses the middle in one arc and
files whatever is still owed in a heap. Article numbers are the law's. Degrees, y down.
"""
import math

import numpy as np

EDGE = 1.0      # the paper binds the pen this far in


def vec(a):
    a = math.radians(a)
    return np.array([math.cos(a), math.sin(a)])


def deg(v):
    return math.degrees(math.atan2(v[1], v[0]))


def press(p, size):
    """R2: outside the paper the pen follows the edge until the circuit comes back."""
    lo, hi = np.array([EDGE, EDGE]), np.array(size, float) - EDGE
    out = [p[0]]
    for a, b in zip(p[:-1], p[1:]):
        ts = []
        for k in (0, 1):
            for lim in (lo[k], hi[k]):
                if (a[k] - lim) * (b[k] - lim) < 0:
                    ts.append((lim - a[k]) / (b[k] - a[k]))
        out += [a + t * (b - a) for t in sorted(ts)] + [b]
    q = np.clip(np.array(out), lo, hi)
    keep = np.r_[True, np.abs(np.diff(q, axis=0)).sum(1) > 1e-9]
    return q[keep]


class Parish:
    def __init__(self, seed, size=(300.0, 218.0), corner=0, way=1, sides=3, levy=110, measure=3.0, stride=4,
                 diligence=(1.0, 1.6, 0.15), zeal=3.0, pace=2.0, error=30.0, verge=(5.0, 26.0), countersign=0.3,
                 fault=0.08, rise=None, turns=(90.0, 18.0), hand=3.0, credit=1 / 15, gap=(12.0, 70.0),
                 clinamen=True):
        self.r = np.random.default_rng(seed)
        self.__dict__.update({k: v for k, v in locals().items() if k not in ("self", "seed")})
        W, H = size
        # corner 0 is lower left and way 1 is clockwise: the Statute's ordinary Round
        c = [np.array(v, float) for v in ((0, H), (0, 0), (W, 0), (W, H))]
        c = [c[(corner + way * i) % 4] for i in range(4)]
        self.S = []
        for i in range(3):
            L = np.linalg.norm(c[i + 1] - c[i])
            t = (c[i + 1] - c[i]) / L
            other = c[(i + 2) % 4] if i < 2 else c[0]
            n = other - c[i + 1] if i < 2 else c[0] - c[3]
            self.S.append((c[i], t, n / np.linalg.norm(n), L))
        self.c = c
        self.lines, self.p, self.h = [[]], np.zeros(2), 0.0
        self.filed = self.credits = 0
        self.lean = self.last_err = 0.0
        self.log = []

    # the pen
    def put(self, p):
        self.p = np.array(p, float)
        self.lines[-1].append(self.p.copy())

    def step(self, h, n):
        self.h = h
        self.put(self.p + n * vec(h))

    # III. the attestation
    def circuit(self, turns=None, side=None, hand=1, heading=0.0, stop=None, slip=None):
        start, h = self.p.copy(), heading
        a, b = turns or self.turns
        for i in range(10):
            self.put(self.p + (side or self.measure) * vec(h))
            if stop is not None and i >= stop:
                return
            t = a if i % 2 == 0 else -b
            if slip and slip[0] == i:
                t *= slip[1]
            h += hand * t + self.r.uniform(-self.hand, self.hand)
        self.put(start)

    def attest(self, countersign=None, clinamen=False):
        r = self.r
        if self.credits + 1 <= self.credit * self.filed and r.random() < 0.06:      # Art. 28
            self.p = self.p + r.uniform(1.5, 4.0) * vec(r.uniform(0, 360))
            self.lines.append([self.p.copy()])
            self.credits += 1
        heading, hand = self.h, r.choice([-1, 1])
        self.filed += 1
        if clinamen:                                       # Art. 29
            for _ in range(1 + r.integers(6, 10)):
                self.circuit((36, -36), self.measure * 0.75, hand, heading + r.uniform(-self.hand, self.hand))
            return
        if r.random() < self.fault:                        # Art. 15
            i = int(r.integers(0, 8))
            self.circuit(hand=hand, heading=heading, slip=(i, r.choice([0, 2])), stop=min(9, i + int(r.integers(1, 5))))
            heading = r.uniform(0, 360)
            self.step(heading, self.pace)
        times = 1
        if r.random() < (self.countersign if countersign is None else countersign):  # Art. 14
            times += int(r.integers(1, 4))
        for _ in range(times):
            self.circuit(hand=hand, heading=heading + r.uniform(-self.hand, self.hand))

    # II. the walk
    def err(self):
        r = self.r
        while True:
            self.lean = 0.985 * self.lean + r.normal(0, 0.05)
            e = self.error * float(np.clip(r.uniform(-1, 1) + 0.6 * self.lean, -1, 1))
            if abs(e - self.last_err) > 0.5 or self.error < 1:      # Art. 6
                self.last_err = e
                return e

    def go_stride(self, a):
        """One stride: a number of paces one way, each with the clerk's error."""
        for _ in range(int(self.stride)):
            self.step(a + self.err() * 0.6, self.pace)

    def side_state(self, k):
        o, t, n, L = self.S[k]
        q = self.p - o
        return float(q @ t), float(q @ n)

    def owed(self, k):
        d = self.diligence[k]
        return self.r.uniform(*self.gap) / d if d > 0 else 1e9

    def burst(self, n):
        r, (W, H), lo = self.r, self.size, self.verge[0]
        for j in range(n):
            if j:
                for _ in range(40):                        # any direction, not off the parish
                    a = r.uniform(0, 360)
                    q = self.p + self.stride * self.pace * vec(a)
                    d = min(q[0], q[1], W - q[0], H - q[1])
                    if lo <= d <= self.verge[1] + 4:
                        break
                self.go_stride(a)
            self.attest()

    def walk(self):
        r = self.r
        lo, hi = self.verge
        o, t, n, L = self.S[0]
        self.put(o + t * r.uniform(lo, lo + 5) + n * r.uniform(lo + 1, max(lo + 2, hi - 2)))
        for k in range(self.sides):
            o, t, n, L = self.S[k]
            base, inward = deg(t), deg(n)
            last = k == self.sides - 1
            end = L - (r.uniform(lo + 1, lo + 6) if last else r.uniform(lo + 1, max(lo + 2, hi - 3)))
            zeal = [r.uniform(2, 4) * self.zeal / 3 for _ in range(2)]
            owed = self.owed(k) * r.uniform(0.2, 1)
            for _ in range(20000):
                s, d = self.side_state(k)
                if s >= end:
                    break
                if d < lo or d > hi:                       # Art. 7
                    self.lean = 0.0
                    for _ in range(int(r.integers(1, 3))):
                        self.step(inward + (0 if d < lo else 180) + r.uniform(-1, 1), self.pace)
                    continue
                self.step(base + self.err(), self.pace)
                corner = s < 30 or s > L - 30
                owed -= self.pace * (2 if corner else 1)   # Art. 19
                if owed <= 0:
                    m = int(r.integers(1, 8))              # Art. 17
                    self.burst(max(1, round(m * zeal[0 if s < 30 else 1])) if corner else m)
                    owed = self.owed(k)
            if not last:                                   # Art. 9
                turn = (deg(self.S[k + 1][1]) - base + 180) % 360 - 180
                m = int(r.integers(1, 6))
                for i in range(1, m):
                    self.step(base + turn * i / m + r.uniform(-15, 15), self.pace)

    # V. the remand and the settlement
    def remand(self):
        r = self.r
        u, v = self.S[1][1] * self.S[1][3], self.S[1][2] * self.S[0][3]
        mid = np.array(self.size) / 2
        for _ in range(500):                               # Art. 23
            b = self.S[1][0] + r.uniform(0.30, 0.55) * u + r.uniform(0.55, 0.78) * v
            if np.linalg.norm(b - mid) > 20:
                break
        a = self.p.copy()
        c = max(1e-6, np.linalg.norm(b - a))
        rise = c * (self.rise or r.uniform(0.2, 1 / 3))
        R = (c * c / 4 + rise * rise) / (2 * rise)
        half = math.asin(min(1, c / 2 / R))
        half = math.pi - half if rise > R else half
        e = (b - a) / c
        up = np.array([e[1], -e[0]])
        up = up if up @ v < 0 else -up                     # bowed away from the Fourth Side
        cen = (a + b) / 2 - up * (R - rise)
        th = np.linspace(-half, half, max(3, round(2 * half * R / 6.0)) + 1)
        arc = np.array([cen + R * (math.sin(x) * e + math.cos(x) * up) for x in th])
        for w in np.diff(arc, axis=0):
            self.step(deg(w) + r.uniform(-3, 3), float(np.linalg.norm(w)))
        self.place = self.p.copy()

    def settle(self, arrears):
        """Art. 24, second sitting: the heap lies in a lane three measures wide, on a bearing of its own."""
        r = self.r
        arrears = max(1 if self.clinamen else 0, arrears)
        cl = int(r.integers(0, arrears)) if self.clinamen else -1
        for _ in range(500):                               # never a Side's bearing nor the arrival's
            b = r.uniform(0, 180)
            if min(b % 90, 90 - b % 90) > 10 and abs((b - self.h + 90) % 180 - 90) > 20:
                break
        u, n = vec(b), vec(b + 90)
        way, size = r.choice([-1, 1]), np.array(self.size)
        side = lambda q: min(q[0], q[1], size[0] - q[0], size[1] - q[1])
        go = self.stride * self.pace
        for j in range(arrears):
            if j:
                q = self.p + way * go * u
                if side(q) < 26 and side(q) < side(self.p):
                    way = -way
                    q = self.p + way * go * u
                # across the lane it stands anywhere; along it, one stride from the last
                off = r.uniform(-1.5, 1.5) * self.measure
                q = q - n * float((q - self.place) @ n) + n * off
                self.go_to(q)
                self.h = r.uniform(0, 360)
            self.attest(countersign=min(1, 2 * self.countersign), clinamen=j == cl)

    def go_to(self, q):
        while np.linalg.norm(q - self.p) > 1.5 * self.pace:
            self.step(deg(q - self.p) + self.err() * 0.3, self.pace)
        self.put(q)

    def round(self):
        self.walk()
        walked = self.filed
        self.remand()
        self.settle(self.levy - walked)
        self.log.append(dict(walked=walked, filed=self.filed, credits=self.credits))
        return self.out()

    def out(self):
        return [press(np.array(l), self.size) for l in self.lines if len(l) > 1]


def assess(seed):
    """Art. 16, R7, R10 to R12: the Office's assessment of one Parish. It gives no reasons."""
    r = np.random.default_rng([seed, 1916])
    A = {}
    A["size"] = (300.0, 218.0) if r.random() < 0.68 else (218.0, 300.0)
    A["corner"], A["way"] = int(r.integers(0, 4)), int(r.choice([-1, 1]))
    A["sides"] = 3 if r.random() < 0.62 else 2
    u = r.random()
    if u < 1 / 3:                                          # R10
        A["levy"] = 0 if r.random() < 0.6 else int(r.integers(1, 10))
    else:
        A["levy"] = int(r.integers(10, 60)) if u < 2 / 3 else int(r.integers(60, 301))
    top = min(20.0, 400 / max(1, A["levy"]))               # R11
    m = 3.0 if r.random() < 0.25 else float(np.exp(r.uniform(np.log(2), np.log(20))))
    A["measure"] = max(2.0, min(m, top)) if A["levy"] <= 200 else 2.0
    A["levy"] = min(A["levy"], int(400 / A["measure"]))
    A["diligence"] = tuple(0.0 if A["levy"] == 0 or r.random() < 0.35 else float(min(3, r.lognormal(-1.6, 0.9)))
                           for _ in range(3))
    A["stride"] = int(r.integers(3, 7)) if r.random() < 0.6 else int(r.choice([1, 2, 7, 8]))
    A["zeal"] = float(r.uniform(1, 5))
    A["pace"] = 2.0 if r.random() < 0.4 else float(r.uniform(1, 4))
    A["error"] = 30.0 if r.random() < 0.3 else float(r.uniform(2, 60))
    lo = 5.0 if r.random() < 0.5 else float(r.uniform(5, 50))
    A["verge"] = (lo, max(lo + 8, float(r.uniform(26, 90))))
    u = r.random()
    if u < 1 / 12:                                         # R12
        a, b = (144.0, -144.0) if r.random() < 0.4 else (float(r.uniform(130, 172)), None)
    else:
        a, b = (90.0, None) if u < 0.55 else (float(r.uniform(60, 118)), None)
    A["turns"] = (a, a - 72 if b is None else b)
    A["countersign"] = 0.3 if r.random() < 0.5 else float(r.uniform(0, 0.8))
    return A
