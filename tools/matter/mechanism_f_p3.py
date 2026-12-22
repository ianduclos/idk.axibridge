"""mechanism, Fable, probes 3: joints cut by the motion they allow.
A link ends in a head. The next link's tongue sits in it. The socket is the tongue swept
through everything the joint may do: nothing in the head is drawn, it is all removed.
"""
import math
import sys

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, "tools/matter")
import ink  # noqa: E402
from mechanism_f_lib import *  # noqa: E402,F403
from mechanism_f_p2 import fillet  # noqa: E402

T = "mechanism"


def tongue(rng, kind, r):
    """Near end of a link, centred on the origin, neck leaving along +x."""
    if kind == "hinge":
        g = circle((0, 0), r)
        if rng.random() < 0.6:  # a tooth: indexed stops leave notches
            a = rng.uniform(100, 260)
            g = unary_union([g, rot(box(r - 1, -1.3, r + rng.uniform(1.5, 3.5), 1.3), a, (0, 0))])
        return g
    w = r * rng.uniform(0.9, 1.6)
    return box(-r * 0.6, -w, r * 0.6, w)  # T head


def make_link(rng, kind_in, kind_out, last=False, first=False):
    L = rng.uniform(34, 80)
    hb = rng.uniform(2.6, 5.5)
    rt = rng.uniform(4.0, 7.0)
    parts = []
    d = dict(L=L, hb=hb, rt=rt)
    if first:
        w = rng.uniform(14, 26)
        base = box(-w * 0.4, -w, w * 0.4, w)
        for s in (-1, 1):
            base = base.difference(circle((0, s * (w - 4.5)), 1.7))
        parts.append(base)
    else:
        parts.append(tongue(rng, kind_in, rt))
    nk = min(hb, rt * 0.55)
    parts.append(box(0, -nk, L, nk))
    x0 = rt + rng.uniform(6, 12)
    if L - x0 > 22:
        parts.append(box(x0, -hb, L, hb))  # body, thicker than the neck
        if rng.random() < 0.5:  # a step or a collar
            xc = rng.uniform(x0, L - 14)
            parts.append(box(xc, -hb - rng.uniform(1.5, 4), xc + rng.uniform(3, 9), hb + rng.uniform(0, 4)))
    g = unary_union(parts)
    if not last:
        R = rng.uniform(1.9, 2.6) * rng.uniform(4.0, 7.0)
        d["R"] = R
        d["head"] = rng.choice(["round", "square", "hex"])
    else:
        end = rng.choice(["plain", "fork", "pad", "hook"])
        if end == "fork":
            g = unary_union([g, box(L - 3, -hb * 2.4, L + 16, hb * 2.4)]).difference(box(L + 2, -hb * 1.2, L + 30, hb * 1.2))
        elif end == "pad":
            g = unary_union([g, box(L, -hb * 3, L + 4, hb * 3)])
        elif end == "hook":
            g = unary_union([g, box(L - 4, -hb, L + 3, hb + 14), box(L - 16, hb + 9, L + 3, hb + 14)])
    return g, d


def build(seed, n=4, kinds=None, stops=None, clr=0.55, rest=None, tries=40, marks=True, axes=False,
          phantom=False, hidden=True, error="none", amount=1.0):
    """error (stolen from o3: parts put back wrong): past = a joint forced beyond its stop,
    pulled = a tongue drawn out of its socket, other = every socket was cut for a different tongue."""
    rng = np.random.default_rng(seed)
    kinds = kinds or [str(rng.choice(["hinge", "hinge", "slide"])) for _ in range(n - 1)]
    stops = stops if stops is not None else [int(rng.choice([0, 0, 5, 7, 9])) for _ in range(n - 1)]
    links = []
    for i in range(n):
        g, d = make_link(rng, kinds[i - 1] if i else None, kinds[i] if i < n - 1 else None, last=i == n - 1, first=i == 0)
        links.append([g, d])
    # joints
    J = []
    for i in range(n - 1):
        d, dn = links[i][1], links[i + 1][1]
        if kinds[i] == "hinge":
            lo = -rng.uniform(15, 100)
            hi = rng.uniform(15, 100)
            J.append(dict(kind="hinge", lo=lo, hi=hi, mount=0.0))
        else:
            J.append(dict(kind="slide", lo=0.0, hi=rng.uniform(14, 34), mount=rng.choice([0, 0, 90, -90, 45, -45, 30])))
    # heads and sockets, in each link's own frame (out-joint at (L, 0))
    for i in range(n - 1):
        g, d = links[i]
        gn, dn = links[i + 1]
        j = J[i]
        L = d["L"]
        R = dn["rt"] + rng.uniform(4, 7)

        def nxt(q, j=j, gn=gn, L=L):
            if j["kind"] == "hinge":
                return mov(rot(gn, q, (0, 0)), L, 0)
            a = math.radians(j["mount"])
            return mov(rot(gn, j["mount"], (0, 0)), L + q * math.cos(a), q * math.sin(a))
        j["place"] = nxt
        if j["kind"] == "hinge":
            hk = d["head"]
            head = circle((L, 0), R) if hk == "round" else (
                box(L - R, -R, L + R, R) if hk == "square" else ngon((L, 0), R / math.cos(math.pi / 6), 6, rng.uniform(0, 60)))
        else:
            wt = dn["rt"] * 1.7 + 4
            head = rot(box(L - dn["rt"] - 4, -wt, L + j["hi"] + dn["rt"] + 3, wt), j["mount"], (L, 0))
        ns = stops[i]
        if ns:
            qs = np.linspace(j["lo"], j["hi"], ns)
        else:
            span = j["hi"] - j["lo"]
            qs = np.linspace(j["lo"], j["hi"], max(8, int(span / (0.5 if j["kind"] == "hinge" else 0.7))))
        j["qs"] = qs
        if error == "other":
            r2 = np.random.default_rng([seed, i, 9])
            decoy, _ = make_link(r2, j["kind"], None, last=True)
            if j["kind"] == "hinge":
                cut = lambda q, L=L, decoy=decoy: mov(rot(decoy, q, (0, 0)), L, 0)  # noqa: E731
            else:
                cut = lambda q, L=L, decoy=decoy, j=j: mov(rot(decoy, j["mount"], (0, 0)), L + q * math.cos(math.radians(j["mount"])), q * math.sin(math.radians(j["mount"])))  # noqa: E731
        else:
            cut = nxt
        room = unary_union([cut(q) for q in qs]).buffer(clr, RES)
        g2 = fillet(unary_union([g, head]), 0.5).difference(room)
        if g2.geom_type == "MultiPolygon":
            g2 = max(g2.geoms, key=lambda p: p.area)
        links[i][0] = g2
    links[-1][0] = fillet(links[-1][0], 0.5)

    # pose: pick joint values, reject self-collision
    best = None
    for _ in range(tries):
        q = [float(rng.choice(j["qs"])) if rest is None else rest[i] for i, j in enumerate(J)]
        pull = [0.0] * (n - 1)
        if error in ("past", "pulled"):
            k = int(rng.integers(0, n - 1)) if n > 2 else 0
            for i, j in enumerate(J):
                if i != k and rng.random() < 0.6:
                    continue
                if error == "past":
                    s_ = rng.choice([-1, 1])
                    over = amount * (rng.uniform(8, 22) if j["kind"] == "hinge" else rng.uniform(3, 8))
                    q[i] = (j["hi"] + over) if s_ > 0 else (j["lo"] - over)
                else:
                    pull[i] = amount * rng.uniform(2.5, 9)
        placed, frames = [], []
        M = lambda g: g  # noqa: E731
        fr = []
        cur = lambda g: g  # noqa: E731
        placed.append(links[0][0])
        chain = [lambda g: g]
        for i in range(n - 1):
            prev = chain[-1]
            pl = J[i]["place"]
            qi = q[i]
            Li = links[i][1]["L"]
            if J[i]["kind"] == "hinge":
                f = (lambda prev, qi, Li, pu: lambda g: prev(mov(rot(mov(g, pu, 0), qi, (0, 0)), Li, 0)))(prev, qi, Li, pull[i])
            else:
                a = math.radians(J[i]["mount"])
                f = (lambda prev, qi, Li, a, m, pu: lambda g: prev(mov(rot(mov(g, 0, pu), m, (0, 0)), Li + qi * math.cos(a), qi * math.sin(a))))(
                    prev, qi, Li, a, J[i]["mount"], pull[i])
            chain.append(f)
            placed.append(f(links[i + 1][0]))
        bad = 0.0
        for a in range(n):
            for b in range(a + 2, n):
                bad += placed[a].buffer(2).intersection(placed[b]).area
        if best is None or bad < best[0]:
            best = (bad, placed, chain, q)
        if bad == 0 or rest is not None:
            break
    _, placed, chain, q = best
    sc = Scene()
    for i, g in enumerate(placed):
        sc.add(g, z=i, w=0.45)
    out = sc.render(hidden=hidden, through=error != "none")
    if marks:
        for i in range(n - 1):
            if J[i]["kind"] == "hinge":
                c = chain[i](Polygon([(links[i][1]["L"], 0), (links[i][1]["L"] + 1, 0), (links[i][1]["L"], 1)]))
                p = np.array(c.exterior.coords[0])
                e = np.array(c.exterior.coords[1]) - p
                out += cross(p, 3.2, ang=math.atan2(e[1], e[0]))
    if axes:
        for i in range(n):
            c = chain[i](LineString([(0, 0), (links[i][1]["L"], 0)]))
            out += centre(c.coords[0], c.coords[1], over=6)
    if phantom:
        i = n - 2
        for qq in (J[i]["lo"], J[i]["hi"]):
            if abs(qq - q[i]) < 1e-6:
                continue
            g = chain[i](J[i]["place"](qq))
            for l in lines(g):
                out += [{"p": dd, "w": 0.2} for dd in dash(l, (7, 1, 1, 1, 1, 1))]
    return out, dict(links=links, J=J, placed=placed, chain=chain, q=q)


def chain_img(seed, **kw):
    out, _ = build(seed, **kw)
    return fit(out, margin=18), (300, 218)


def joint_alone(seed, kind="hinge", stops=0, win=34, **kw):
    """One joint, big, the bars broken off by the long-break convention."""
    out, info = build(seed, n=2, kinds=[kind], stops=[stops], **kw)
    L = info["links"][0][1]["L"]
    a, b = info["placed"]
    # break both bars at distance win from the joint
    def brk(g, p, u):
        n = np.array([-u[1], u[0]])
        z = [p + n * 60, p + n * 3, p + n * 1.2 + u * 2.2, p - n * 1.2 - u * 2.2, p - n * 3, p - n * 60]
        far = Polygon([*z, p - n * 60 + u * 400, p + n * 60 + u * 400])
        return g.difference(far)
    pj = np.array([L, 0.0])
    a2 = brk(a, pj - np.array([win, 0.0]), np.array([-1.0, 0.0]))
    q = info["q"][0]
    J = info["J"][0]
    if J["kind"] == "hinge":
        ang = math.radians(q)
        ub = np.array([math.cos(ang), math.sin(ang)])
        pb = pj + ub * win
    else:
        ang = math.radians(J["mount"])
        ub = np.array([math.cos(ang), math.sin(ang)])
        pb = pj + ub * (win + q)
    b2 = brk(b, pb, ub)
    if a2.geom_type == "MultiPolygon":
        a2 = max(a2.geoms, key=lambda g: g.area)
    if b2.geom_type == "MultiPolygon":
        b2 = max(b2.geoms, key=lambda g: g.area)
    sc = Scene()
    sc.add(a2, z=0, w=0.5)
    sc.add(b2, z=1, w=0.5)
    out = sc.render(through=kw.get("error", "none") != "none")
    if J["kind"] == "hinge":
        out += cross(pj, 3.5)
    return fit(out, margin=24), (300, 218)


PROBES = {
    "f-41-past": lambda: joint_alone(2, stops=7, error="past"),
    "f-42-pulled": lambda: joint_alone(2, stops=7, error="pulled"),
    "f-43-other": lambda: joint_alone(2, stops=7, error="other"),
    "f-44-other": lambda: joint_alone(9, stops=0, error="other"),
    "f-45-past-slide": lambda: joint_alone(3, kind="slide", error="past"),
    "f-46-arm-other": lambda: chain_img(4, n=5, kinds=["hinge"] * 4, error="other"),
    "f-47-arm-pulled": lambda: chain_img(1, error="pulled", amount=1.5),
    "f-48-arm-past": lambda: chain_img(2, n=5, error="past"),
    "f-49-other-slide": lambda: joint_alone(12, kind="slide", stops=0, error="other"),
    "f-50-other": lambda: joint_alone(21, stops=9, error="other"),
    "f-29-joint-alone": lambda: joint_alone(1),
    "f-30-joint-indexed": lambda: joint_alone(2, stops=7),
    "f-31-joint-slide": lambda: joint_alone(3, kind="slide"),
    "f-32-joint-indexed": lambda: joint_alone(4, stops=11),
    "f-33-chain": lambda: chain_img(1),
    "f-34-chain": lambda: chain_img(2, n=5),
    "f-35-chain": lambda: chain_img(3, n=3),
    "f-36-chain-hinges": lambda: chain_img(4, n=6, kinds=["hinge"] * 5),
    "f-37-chain-slides": lambda: chain_img(5, n=4, kinds=["slide"] * 3),
    "f-38-chain-axes": lambda: chain_img(6, n=4, axes=True),
    "f-39-chain-phantom": lambda: chain_img(7, n=3, phantom=True),
    "f-40-chain-long": lambda: chain_img(8, n=9),
}

if __name__ == "__main__":
    want = sys.argv[1:] or list(PROBES)
    for n in want:
        try:
            st, size = PROBES[n]()
            ink.save(T, n, st, size=size, params={"probe": n})
            print("ok", n, len(st))
        except FileExistsError:
            print("exists", n)
