"""exceptions2, second law: the Act of Rehearsal (matter-f3's finding, matter-o1's draft, both amended; matter-o1 built it).

Every sheet is performed twice from one Part (a list of lengths and bends). The first performance is played with a
flat plate held at one angle; what it passes over is Taken, and it is never shown. The second plays the same Part
with a point, at another size, from another place, and may not enter what is Taken. Told to go in, it leans, slides
along an edge nobody can see, and rubs; its patience runs out and it goes on from wherever it has been pushed to.

    .local/gesture/.venv/bin/python tools/matter/exceptions2_rehearsal_gen.py --seed 1 --count 12
    ... --set patience=60 --set corners=0.8
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np
from shapely import contains_xy, prepare
from shapely.geometry import Polygon

sys.path.insert(0, str(Path(__file__).parent))
import ink  # noqa: E402
from exceptions2_f_sweep import R, T, sweep  # noqa: E402

W, H = 300, 218
STEP = 0.7
PARAMS = {
    "part": dict(default=0, min=0, max=60, help="how many instructions in the Part; 0 = by lot, 8 to 40"),
    "phrase": dict(default=0, min=0, max=60, help="instructions in the phrase the Part keeps repeating; 0 = by lot, 3 to 11"),
    "corners": dict(default=-1.0, min=-1.0, max=1.0, help="share of sudden corners against steady curves; -1 = by lot"),
    "plate": dict(default=0.0, min=0.0, max=90.0, help="length of the unseen plate, mm; 0 = by lot, 6 to 50"),
    "angle": dict(default=-1.0, min=-1.0, max=180.0, help="angle the plate is held at; -1 = by lot"),
    "patience": dict(default=0.0, min=0.0, max=200.0, help="how long it leans on one instruction, mm; 0 = by lot, 5 to 40"),
    "size": dict(default=0.0, min=0.0, max=3.0, help="size of the second performance against the first; 0 = by lot, 0.6 to 1.7"),
    "rub": dict(default=1.0, min=0.0, max=3.0, help="how readily it slips back while leaning"),
}


def score(rng, n, corners, phrase):
    """The Part: (length, total bend in degrees, sudden?). One phrase, said again and again until the Part is full."""
    hand = rng.choice([-1, 1])
    out = []
    for _ in range(min(n, phrase)):
        L = float(np.exp(rng.uniform(math.log(8), math.log(190))))
        side = hand if rng.random() < 0.68 else -hand
        if rng.random() < corners:
            out.append((L, side * rng.uniform(35, 155), True))
        else:
            out.append((L, side * min(300.0, L * rng.uniform(0.1, 2.6)), False))
    return [out[i % len(out)] for i in range(n)]


def bounce(p, h, m=3.0):
    """Turn a heading back in at the sheet's edge."""
    dx, dy = math.cos(h), math.sin(h)
    if (p[0] < m and dx < 0) or (p[0] > W - m and dx > 0):
        dx = -dx
    if (p[1] < m and dy < 0) or (p[1] > H - m and dy > 0):
        dy = -dy
    return math.atan2(dy, dx)


def first(part, p, h):
    q = [np.array(p, float)]
    for L, b, sudden in part:
        if sudden:
            h += math.radians(b)
        k = 0.0 if sudden else math.radians(b) / L
        m = max(1, int(L / 2.0))
        for j in range(m):
            h = bounce(q[-1], h + k * 2.0 * 2 * (j + 0.5) / m)
            q.append(q[-1] + 2.0 * np.array([math.cos(h), math.sin(h)]))
    return np.array(q)


def generate(seed, **params):
    v = {k: d["default"] for k, d in PARAMS.items()}
    v.update(params)
    rng = np.random.default_rng(int(seed) + 88000)
    lot = dict(n=int(rng.integers(8, 41)), corners=rng.uniform(0.05, 0.75), plate=float(np.exp(rng.uniform(math.log(6), math.log(50)))),
               wide=rng.uniform(1, 8), angle=rng.uniform(0, 180), patience=rng.uniform(5, 40), size=float(np.exp(rng.uniform(math.log(0.6), math.log(1.7)))))
    n = int(v["part"]) or lot["n"]
    phrase = int(v["phrase"]) or int(rng.integers(3, 12))
    corners = lot["corners"] if v["corners"] < 0 else v["corners"]
    plate = v["plate"] or lot["plate"]
    angle = lot["angle"] if v["angle"] < 0 else v["angle"]
    patience = v["patience"] or lot["patience"]
    size = v["size"] or lot["size"]
    part = score(rng, n, corners, phrase)

    # the first performance: complete, and never shown
    q = first(part, (rng.uniform(40, W - 40), rng.uniform(40, H - 40)), rng.uniform(0, 2 * math.pi))
    a, b = plate / 2, lot["wide"] / 2
    tool = Polygon([(-a, -b), (a, -b), (a, b), (-a, b)])
    taken = sweep(tool, [T(x, y) @ R(angle) for x, y in q])
    prepare(taken)

    def shut(x, y):
        return bool(contains_xy(taken, x, y))

    free = [p for p in rng.uniform((8, 8), (W - 8, H - 8), (600, 2)) if not shut(*p)]
    if not free:
        generate.last = dict(taken=taken, first=q, note="no free ground")
        return [], (W, H)
    owed = len(q) * 2.0
    p, h, line, spent, rubbed, leant, touches = None, 0.0, [], 0.0, 0.0, 0.0, 0
    through = int(rng.integers(0, n))

    def go(L, k, calm=False):
        """Play one instruction. Returns False when the sheet's edge ends the debt."""
        nonlocal p, h, spent, rubbed, leant, touches
        done = tired = 0.0
        contact = False
        due = rng.exponential(14.0)
        while spent < owed and (done < L or (calm and shut(*p))):
            h = bounce(p, h + k * STEP * (2 * min(done / L, 1.0) if L > 8.01 else 1.0), 2.0)
            t = p + STEP * np.array([math.cos(h), math.sin(h)])
            if calm or not shut(*t):
                contact = False
                p = t
            else:
                hit = None
                for d in range(4, 100, 4):
                    for s in (1, -1):
                        g = h + s * math.radians(d)
                        u = p + STEP * np.array([math.cos(g), math.sin(g)])
                        if not shut(*u) and 1 < u[0] < W - 1 and 1 < u[1] < H - 1:
                            hit = (u, d)
                            break
                    if hit:
                        break
                touches += not contact
                contact = True
                if hit is None or tired > patience:
                    return
                p = hit[0]
                tired += STEP
                leant += STEP
                due -= STEP * v["rub"] * (0.3 + 2.2 * math.sin(math.radians(min(hit[1], 90))))
                if due <= 0:
                    due = rng.exponential(14.0)
                    push = math.sin(math.radians(min(hit[1], 90)))
                    m = int(rng.uniform(3, 6 + 16 * push) / STEP)
                    back = line[-m:][::-1]
                    if len(back) > 3:
                        off = rng.uniform(0.4, 1.0 + 2.6 * push)
                        away = p - t
                        away = away / (np.hypot(*away) + 1e-9)
                        out_ = [x + away * off * ((i + 1) / len(back)) ** 0.7 for i, x in enumerate(back)]
                        n_ = len(back)
                        in_ = [out_[-1] + (p - out_[-1]) * ((i + 1) / n_) + away * off * 0.35 * math.sin(math.pi * (i + 1) / n_) for i in range(n_)]
                        if not any(shut(*x) for x in out_[1:] + in_[:-1]):
                            line.extend(out_ + in_)
                            spent += 2 * n_ * STEP
                            rubbed += 2 * n_ * STEP
            line.append(p)
            spent += STEP
            done += STEP

    # Article 4: a performance that never meets the first, or can't get out of the pocket it began in, is begun again elsewhere
    best = None
    for begun, p0 in enumerate(free[:14]):
        p, h = np.array(p0), rng.uniform(0, 2 * math.pi)
        line, spent, rubbed, leant, touches = [p], 0.0, 0.0, 0.0, 0
        k = 0.0
        for i, (L, bend, sudden) in enumerate(part):
            if sudden:
                h += math.radians(bend)
            k = 0.0 if sudden else math.radians(bend) / (L * size)
            go(L * size, k, calm=i == through)
        debt = owed - spent
        x0 = spent
        while spent < owed:             # paid in the open, as one continuation; at the sheet's edge the rest lapses
            s0 = spent
            go(8.0, k)
            k *= 0.92           # the bend slackens as the debt is paid
            if spent == s0 or not (3 < p[0] < W - 3 and 3 < p[1] < H - 3):
                break
        span = np.ptp(np.array(line), axis=0)
        reach = float(np.hypot(*span))
        met = min(touches, 5) / 5 * min(1.0, reach / 170) * min(1.0, spent / 500)
        if best is None or met > best[0]:
            best = (met, line, spent, rubbed, leant, touches, debt, x0, begun)
        if met >= 1:
            break
    met, line, spent, rubbed, leant, touches, debt, x0, begun = best
    generate.last = dict(taken=taken, first=q, n=n, phrase=phrase, corners=round(corners, 2), plate=round(plate, 1), angle=round(angle), patience=round(patience, 1), size=round(size, 2),
                         owed=round(owed), spent=round(spent), debt=round(debt), debt_paid=round(spent - x0), leant=round(leant / max(spent, 1), 2),
                         rubbed=round(rubbed / max(spent, 1), 2), touches=touches, begun_again=begun, taken_share=round(taken.area / W / H, 2))
    L = np.clip(np.array(line), 0.5, (W - 0.5, H - 0.5))
    return [{"p": L, "w": 0.4}], (W, H)


if __name__ == "__main__":
    ap_ = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap_.add_argument("--seed", type=int, default=1)
    ap_.add_argument("--count", type=int, default=1)
    ap_.add_argument("--set", action="append", default=[], metavar="name=value")
    ap_.add_argument("--prefix", default="o-reh")
    ap_.add_argument("--dry", default="", help="draw to this folder instead, for the workbench")
    a = ap_.parse_args()
    over = {}
    for kv in a.set:
        k_, x_ = kv.split("=", 1)
        if k_ not in PARAMS:
            sys.exit(f"unknown parameter {k_}; known: {', '.join(PARAMS)}")
        over[k_] = type(PARAMS[k_]["default"])(float(x_))
    for sd in range(a.seed, a.seed + a.count):
        st, sz = generate(sd, **over)
        info = {k_: x_ for k_, x_ in generate.last.items() if k_ not in ("taken", "first")}
        tag = "".join(f"-{k_}{x_:g}" for k_, x_ in over.items())
        print(sd, info)
        if a.dry:
            ink.draw(st, sz).save(f"{a.dry}/r{tag}-{sd}.png")
        else:
            try:
                ink.save("exceptions2", f"{a.prefix}{tag}-{sd}", st, size=sz, seed=sd, params=dict(over, **info))
            except FileExistsError:
                print("exists", sd)
