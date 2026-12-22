"""EXCEPTIONS, the Statute of the Round. One pen walks two or three sides of the sheet in a margin it only finds by
leaving it, files small closed figures it owes, crosses the empty middle on one arc, and pays the rest in one bar.
A parameter left at "assessed" is fixed by the seed, for no stated reason.

    .local/gesture/.venv/bin/python tools/matter/exceptions_gen.py --seed 1 --count 12 --set levy=0
"""
from exceptions_cli import cli, resolve
from exceptions_round import Parish, assess

A = "assessed"
PARAMS = dict(
    levy=dict(default=A, min=0, max=300, help="How many figures the sheet owes; at 0 the arc delivers a single ring."),
    measure=dict(default=A, min=2.0, max=20.0, help="Side of every figure in mm; 3 is a small mark, 20 fills a hand."),
    zeal=dict(default=A, min=0.0, max=4.0, help="How much is filed along the sides; at 0 all of it waits for the bar in the middle."),
    stride=dict(default=A, min=1, max=8, help="Paces from one figure to the next: 1 makes piles, 8 makes chains."),
    margin=dict(default=A, min=8.0, max=90.0, help="How deep into the sheet the walk may wander before it corrects itself."),
    error=dict(default=A, min=2.0, max=60.0, help="How unsteady the walk is, in degrees: near 2 almost ruled, at 60 a torn edge."),
    sharpness=dict(default=A, min=60.0, max=172.0, help="Outer turn of the figure: 72 a pentagon, 90 the ordinary figure, 160 barbs."),
    sides=dict(default=A, choices=[2, 3], help="How many sides of the sheet are walked before the crossing."),
    start=dict(default=A, choices=["lower left", "upper left", "upper right", "lower right"], help="The corner where the pen goes down."),
    format=dict(default=A, choices=["landscape", "upright"], help="Which way the sheet stands."))


def generate(seed, **params):
    v, k = resolve(PARAMS, params), assess(seed)
    if "levy" in v or "measure" in v:                      # R11: what was not set gives way to what was
        if "measure" not in v:
            k["measure"] = max(2.0, min(k["measure"], 400 / max(1, v["levy"])))
        elif "levy" not in v:
            k["levy"] = min(k["levy"], int(400 / v["measure"]))
    if "levy" in v:
        if v["levy"] and not k["levy"]:                    # a sheet drawn at nil still needs some diligence
            k["diligence"] = (0.2, 0.3, 0.05)
        elif not v["levy"]:
            k["diligence"] = (0.0, 0.0, 0.0)
        k["levy"] = v["levy"]
    k.update({n: v[n] for n in ("measure", "stride", "error", "sides") if n in v})
    if "zeal" in v:
        k["diligence"] = tuple(v["zeal"] * d for d in (1.0, 1.6, 0.15))
    if "margin" in v:
        lo = min(k["verge"][0], v["margin"] / 2)
        k["verge"] = (max(2.0, lo), v["margin"])
    if "sharpness" in v:
        k["turns"] = (v["sharpness"], v["sharpness"] - 72)
    if "start" in v:
        k["corner"] = PARAMS["start"]["choices"].index(v["start"])
    if "format" in v:
        k["size"] = (300.0, 218.0) if v["format"] == "landscape" else (218.0, 300.0)
    p = Parish(seed, **k)
    return p.round(), p.size


if __name__ == "__main__":
    cli(generate, PARAMS, "o-round", __doc__)
