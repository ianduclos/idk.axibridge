"""mechanism, Fable's rough generator: clearance.
Every cut in every part is the room another part needs to move. Nothing else is drawn.

  .local/gesture/.venv/bin/python tools/matter/mechanism_f_gen.py --seed 1 --count 12 --set subject=joint
"""
import argparse
import sys

import numpy as np

sys.path.insert(0, "tools/matter")
import ink  # noqa: E402
from mechanism_f_lib import fit  # noqa: E402
import mechanism_f_p2 as P2  # noqa: E402
import mechanism_f_p3 as P3  # noqa: E402

PARAMS = {
    "subject": dict(default="any", choices=["any", "joint", "arm", "key"],
                    help="One joint broken out of its bars, a whole arm of joints, or a key in the housing it sweeps."),
    "links": dict(default=0, min=0, max=9, help="Links in an arm; 0 lets the seed choose 3 to 6."),
    "stops": dict(default=-1, min=-1, max=13,
                  help="Resting places per joint: 0 is a free joint with a smooth socket, more leave a notch each; -1 lets the seed choose."),
    "slides": dict(default=0.3, min=0.0, max=1.0, help="Share of joints that slide in a slot instead of turning in a socket."),
    "shell": dict(default=0.3, min=0.0, max=1.0, help="For a key: chance its housing is a thin wall round its room instead of a block."),
    "axes": dict(default=False, choices=[False, True], help="Draw the centre line of every link."),
    "phantom": dict(default=False, choices=[False, True], help="Draw the far position of the moving part in chain line."),
}


def generate(seed, **p):
    q = {k: v["default"] for k, v in PARAMS.items()}
    q.update(p)
    rng = np.random.default_rng([seed, 77])
    sub = q["subject"]
    if sub == "any":
        sub = str(rng.choice(["joint", "arm", "key"], p=[0.4, 0.35, 0.25]))
    st = int(q["stops"]) if int(q["stops"]) >= 0 else int(rng.choice([0, 0, 5, 7, 9, 11]))
    if sub == "joint":
        kind = "slide" if rng.random() < q["slides"] else "hinge"
        return P3.joint_alone(seed, kind=kind, stops=st)
    if sub == "arm":
        n = int(q["links"]) or int(rng.integers(3, 7))
        kinds = ["slide" if rng.random() < q["slides"] else "hinge" for _ in range(n - 1)]
        stops = [st if int(q["stops"]) >= 0 else int(rng.choice([0, 0, 5, 7, 9])) for _ in range(n - 1)]
        return P3.chain_img(seed, n=n, kinds=kinds, stops=stops, axes=q["axes"], phantom=q["phantom"])
    kind = str(rng.choice(["bayonet", "gate", "twoturn", "latch"]))
    stops = {0: st} if st and kind in ("latch", "bayonet") else None
    return P2.assemble(seed, kind, housing="shell" if rng.random() < q["shell"] else "block", stops=stops,
                       phantom=q["phantom"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--prefix", default="f-gen")
    a = ap.parse_args()
    kw = {}
    for s in a.set:
        k, v = s.split("=")
        d = PARAMS[k]["default"]
        kw[k] = (v == "True") if isinstance(d, bool) else type(d)(v)
    for s in range(a.seed, a.seed + a.count):
        st, size = generate(s, **kw)
        try:
            ink.save("mechanism", f"{a.prefix}-{s:03d}", st, size=size, seed=s, params=kw)
            print("ok", s)
        except FileExistsError:
            print("exists", s)
