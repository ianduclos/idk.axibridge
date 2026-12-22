"""The Statute of the Round (.local/matter/out/exceptions/law.md), built literally.

Article numbers in the comments are the law's own. Headings are degrees, y is down.
"""
import math

import numpy as np

W, H = 300.0, 218.0
# origin, direction walked, inward normal, length (Art. 1)
SIDES = [((0, H), (0, -1), (1, 0), H), ((0, 0), (1, 0), (0, 1), W), ((W, 0), (0, 1), (-1, 0), H)]


def vec(a):
    a = math.radians(a)
    return np.array([math.cos(a), math.sin(a)])


class Clerk:
    def __init__(self, seed, levy=110, diligence=(1.0, 1.6, 0.15), corner_zeal=3.0, pace=2.0, error=30.0,
                 verge=(5.0, 26.0), countersign=0.3, fault=0.08, remand_rise=None, turns=(90.0, 18.0),
                 side=3.0, sides=10, hand=3.0, credit=1 / 15, gap=(12.0, 70.0), spread=38.0, clinamen=True):
        self.r = np.random.default_rng(seed)
        self.__dict__.update({k: v for k, v in locals().items() if k not in ("self", "seed")})
        self.lines = [[]]
        self.p = np.zeros(2)
        self.h = -90.0
        self.filed = 0
        self.credits = 0
        self.log = []          # (kind, x, y, article) for the magistrate

    # the pen
    def put(self, p):
        self.p = np.array(p, float)
        self.lines[-1].append(self.p.copy())

    def step(self, h, n):
        self.h = h
        self.put(self.p + n * vec(h))

    # III. the attestation
    def circuit(self, turns=None, side=None, hand=1, heading=0.0, stop=None, slip=None):
        """Ten sides from where the clerk stands. slip=(index, factor): that turn is missed (0) or doubled (2)."""
        start, h = self.p.copy(), heading
        a, b = turns or self.turns
        for i in range(self.sides):
            self.put(self.p + (side or self.side) * vec(h))
            if stop is not None and i >= stop:
                return
            t = a if i % 2 == 0 else -b
            if slip and slip[0] == i:
                t *= slip[1]
            h += hand * t + self.r.uniform(-self.hand, self.hand)
        self.put(start)                                    # Art. 12, closed anyway

    def attest(self, countersign=None, clinamen=False):
        r = self.r
        if self.credits + 1 <= self.credit * self.filed and r.random() < 0.06:      # Art. 28
            self.p = self.p + r.uniform(1.5, 4.0) * vec(r.uniform(0, 360))
            self.lines.append([self.p.copy()])
            self.credits += 1
        heading = self.h
        if clinamen:                                       # Art. 29
            hand = r.choice([-1, 1])
            self.log.append(("clinamen", *self.p))
            for _ in range(1 + r.integers(6, 10)):
                self.circuit((36, -36), self.side * 0.75, hand, heading + r.uniform(-self.hand, self.hand))
            self.filed += 1
            return
        if r.random() < self.fault:                        # Art. 15
            i = int(r.integers(0, self.sides - 2))
            self.log.append(("fault", *self.p))
            self.circuit(hand=r.choice([-1, 1]), heading=heading, slip=(i, r.choice([0, 2])),
                         stop=min(self.sides - 1, i + int(r.integers(1, 5))))
            self.h = heading = self.h + r.uniform(-90, 90)
            self.step(self.h, self.pace)
        hand = r.choice([-1, 1])                           # Art. 10
        times = 1
        if r.random() < (self.countersign if countersign is None else countersign):  # Art. 14
            times += int(r.integers(1, 4))
        for _ in range(times):
            self.circuit(hand=hand, heading=heading + r.uniform(-self.hand, self.hand))
        self.filed += 1
        self.log.append(("att", *self.p))

    # II. the walk
    def err(self):
        r, last = self.r, getattr(self, "last_err", 0.0)
        while True:
            # the lean wanders by itself; the error is drawn round it, inside the lawful bound
            self.lean = 0.985 * getattr(self, "lean", 0.0) + r.normal(0, 0.05)
            e = self.error * float(np.clip(r.uniform(-1, 1) + 0.6 * self.lean, -1, 1))
            if abs(e - last) > 0.5 or self.error < 1:      # Art. 6
                self.last_err = e
                return e

    def side_state(self, k):
        o, t, n, L = SIDES[k]
        q = self.p - np.array(o)
        return float(q @ np.array(t)), float(q @ np.array(n)), L

    def burst_gap(self, k):
        d = self.diligence[k]
        return self.r.uniform(*self.gap) / d if d > 0 else 1e9

    def walk(self, filing=True):
        r = self.r
        lo, hi = self.verge
        self.put((r.uniform(lo + 2, hi - 2), H - r.uniform(lo + 1, lo + 5)))
        for k in range(3):
            o, t, n, L = SIDES[k]
            base = math.degrees(math.atan2(t[1], t[0]))
            inward = math.degrees(math.atan2(n[1], n[0]))
            # Art. 9: where this side is given up, and in how many paces the turn is taken
            end = L - r.uniform(lo + 1, max(lo + 2, hi - 3)) if k < 2 else L - r.uniform(lo + 1, lo + 6)
            zeal = [r.uniform(2, 4) * self.corner_zeal / 3 for _ in range(2)]
            owed = self.burst_gap(k) * r.uniform(0.2, 1)
            guard = 0
            while guard < 20000:
                guard += 1
                s, d, _ = self.side_state(k)
                if s >= end:
                    break
                if d < lo or d > hi:                       # Art. 7
                    for _ in range(int(r.integers(1, 3))):
                        self.step(inward + (0 if d < lo else 180) + r.uniform(-1, 1), self.pace)
                    continue
                self.step(base + self.err(), self.pace)
                corner = s < 30 or s > L - 30
                owed -= self.pace * (2 if corner else 1)   # Art. 19
                if filing and owed <= 0:
                    n_b = int(r.integers(1, 8))            # Art. 17
                    if corner:
                        n_b = max(1, round(n_b * zeal[0 if s < 30 else 1]))
                    for j in range(n_b):
                        if j:
                            for _ in range(int(r.integers(1, 4))):
                                a = r.uniform(0, 360)
                                q = self.p + self.pace * vec(a)
                                if min(q[0], q[1], W - q[0], H - q[1]) < lo:
                                    a += 180
                                self.step(a, self.pace)
                        self.attest()
                    owed = self.burst_gap(k)
            if k < 2:
                t2 = SIDES[k + 1][1]
                goal = math.degrees(math.atan2(t2[1], t2[0]))
                m = int(r.integers(1, 6))
                for i in range(1, m):
                    self.step(base + ((goal - base + 180) % 360 - 180) * i / m + r.uniform(-15, 15), self.pace)

    # V. the remand and the settlement
    def remand(self, place=None):
        r = self.r
        while place is None:
            q = np.array([r.uniform(0.30, 0.55) * W, r.uniform(0.55, 0.78) * H])
            if math.hypot(q[0] - W / 2, q[1] - H / 2) > 20:
                place = q
        a, b = self.p.copy(), np.array(place, float)
        c = np.linalg.norm(b - a)
        rise = c * (self.remand_rise or r.uniform(0.2, 1 / 3))
        R = (c * c / 4 + rise * rise) / (2 * rise)
        half = math.asin(min(1, c / 2 / R))
        if rise > R:
            half = math.pi - half
        u = (b - a) / c
        up = np.array([u[1], -u[0]])
        up = up if up[1] < 0 else -up
        cen = (a + b) / 2 - up * (R - rise)
        n = max(3, round(2 * half * R / 6.0))
        th = np.linspace(-half, half, n + 1)
        arc = np.array([cen + R * (math.sin(x) * u + math.cos(x) * up) for x in th])
        for v in np.diff(arc, axis=0):                     # Art. 22
            self.step(math.degrees(math.atan2(v[1], v[0])) + r.uniform(-3, 3), float(np.linalg.norm(v)))
        self.place = self.p.copy()

    def settle(self, arrears):
        """Art. 24. The heap leans along one axis and has a second foot, so it is not round."""
        r = self.r
        arrears = max(1, arrears)
        c, starts = self.place, [self.place.copy()]
        ax = vec(r.uniform(0, 360))
        cl = int(r.integers(0, arrears)) if self.clinamen else -1
        ratio = r.uniform(0.35, 0.6)
        for j in range(arrears):
            if j:
                for _ in range(200):
                    i = len(starts) - 1 if r.random() < 0.6 else int(r.integers(0, len(starts)))
                    q = starts[i] + r.uniform(0.5, 3) * self.pace * vec(r.uniform(0, 360))
                    v = q - c
                    x, y = v @ ax, v @ np.array([-ax[1], ax[0]])
                    # lopsided: long one way, short the other
                    reach = self.spread - 9
                    if math.hypot(x / (1.0 if x > 0 else 0.55), y / ratio) < reach:
                        break
                while np.linalg.norm(q - self.p) > self.pace * 1.5:      # travel is itself walked in paces
                    d = q - self.p
                    self.step(math.degrees(math.atan2(d[1], d[0])) + r.uniform(-20, 20), self.pace)
                self.h = math.degrees(math.atan2(*(q - self.p)[::-1])) + r.uniform(-40, 40)
                self.put(q)
                starts.append(q)
            self.attest(countersign=min(1, 2 * self.countersign), clinamen=j == cl)

    def round(self):
        self.walk()
        walked = self.filed
        self.remand()
        self.settle(self.levy - walked)
        self.log.append(("reckoning", walked, self.filed, self.credits))
        return self.out()

    def out(self):
        return [np.array(l) for l in self.lines if len(l) > 1]
