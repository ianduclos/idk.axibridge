"""exceptions2: the Act of Release (matter-o1 wrote the law, matter-f3 built it).

One Person is one unbroken line. It carries a flat Body that is never drawn, walks straight, and when the Body
would come over ink, the sheet's edge or closed ground it turns by its one Habit. The sheet was folded before
anyone arrived and is treated as folded: ink at a place lying with yours in the packet stops you in open paper.
A stuck Person goes back along its own line (on it, beside it, or drifting off it), further each time and with a
Body worn smaller, and tries again. When that is spent it stops; only whoever has paid more than everyone stuck
before it is Released and goes home in one calm straight line, through everything. Near what could stop it the
line trembles. The Released do not tremble.

    .local/gesture/.venv/bin/python tools/matter/exceptions2_gen.py --seed 1 --count 12
    ... --set persons=1 --set folds=0 --set back=drift
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ink  # noqa: E402
from exceptions2_release import act, W, H  # noqa: E402

PARAMS = {
    "persons": dict(default=0, min=0, max=14, help="how many Persons the sheet admits; 0 = by lot, 1 to 14"),
    "folds": dict(default=-1, min=-1, max=3, help="creases in the sheet before anyone enters; -1 = by lot, 1 to 3; 0 = an unfolded sheet"),
    "body": dict(default="any", choices=["any", "small", "giant", "needle"], help="the census: small Bodies, giants (up to 70 x 25), or long thin ones"),
    "back": dict(default="any", choices=["any", "on", "beside", "drift"], help="how the stuck go back along their own line"),
    "appeals": dict(default=-1, min=-1, max=60, help="Appeals each Person has for life; -1 = by lot, 0 = nobody may go back"),
    "habit": dict(default=0.0, min=0.0, max=170.0, help="the one angle everybody turns by; 0 = each its own, 35 to 170"),
    "homesick": dict(default=2.0, min=0.0, max=6.0, help="how hard a walk bends toward its Domicile at half its Due, degrees per mm"),
    "tremble": dict(default=1.2, min=0.0, max=3.0, help="how far the pen shakes when about to touch, mm"),
    "reach": dict(default=9.0, min=1.0, max=30.0, help="from how far the hand knows something is there, mm"),
}


def generate(seed, **params):
    q = {k: d["default"] for k, d in PARAMS.items()}
    q.update(params)
    v = dict(homesick=float(q["homesick"]), tremble=float(q["tremble"]), reach=float(q["reach"]), folds=int(q["folds"]), persons=int(q["persons"]))
    if q["body"] == "small":
        v["giant"] = False
    elif q["body"] == "giant":
        v["giant"] = True
    elif q["body"] == "needle":
        v.update(giant=True, body="needle")
    if q["back"] != "any":
        v["back"] = q["back"]
    if int(q["appeals"]) >= 0:
        v["appeals"] = int(q["appeals"])
    if float(q["habit"]) > 0:
        v["habit"] = min(170.0, max(35.0, float(q["habit"])))
    s = act(int(seed), **v)
    generate.last = s
    return [{"p": p, "w": 0.4} for p in s.strokes if len(p) > 1], (W, H)


def _val(name, txt):
    d = PARAMS[name]["default"]
    return txt if isinstance(d, str) else type(d)(float(txt))


if __name__ == "__main__":
    ap_ = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap_.add_argument("--seed", type=int, default=1)
    ap_.add_argument("--count", type=int, default=1)
    ap_.add_argument("--set", action="append", default=[], metavar="name=value")
    ap_.add_argument("--prefix", default="f-gen")
    a = ap_.parse_args()
    over = {}
    for kv in a.set:
        k, x = kv.split("=", 1)
        if k not in PARAMS:
            sys.exit(f"unknown parameter {k}; known: {', '.join(PARAMS)}")
        over[k] = _val(k, x)
    for sd in range(a.seed, a.seed + a.count):
        st, size = generate(sd, **over)
        s = generate.last
        lv = [r for r in s.record if r.get("entered")]
        info = dict(over, persons_entered=len(lv), released=sum("released_at" in r for r in lv), detained=sum(bool(r.get("detained")) for r in lv),
                    afraid_share=round(s.afraid / max(1, s.steps), 2), record=s.record)
        tag = "".join(f"-{k}{x}" for k, x in over.items())
        try:
            ink.save("exceptions2", f"{a.prefix}{tag}-{sd}", st, size=size, seed=sd, params=info)
            print(f"{a.prefix}{tag}-{sd}: persons {len(lv)}, released {info['released']}, detained {info['detained']}, trembling {info['afraid_share']},",
                  "back", [r["back"] for r in lv], "paid", [r["paid"] for r in lv])
        except FileExistsError:
            print("exists", sd)
