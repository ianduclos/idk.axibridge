"""outsider generator: built wire things, moving, drawn by a sheet whose every point is exposed at its own moment.

    from outsider_gen import generate, PARAMS
    strokes, size = generate(7, clock="lumpy", lump=.5)

    .local/gesture/.venv/bin/python tools/matter/outsider_gen.py --seed 100 --count 12 --set clock=line --set object=truss

A wire object (a lattice, a plan, a tray of parts...) turns or rocks. The paper has a clock: phi(x, y) is the moment
at which that point of the sheet looks at the object. A clean sweep (slit) shears and repeats the thing; a lumpy clock
closes it into rings and limbs; a clock that spreads from a line gathers it round that line; and with generations > 0
the finished drawing becomes the clock of the next one. Nothing is random after the seed. Offline, numpy/scipy/skimage.
"""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from outsider_shutter import *           # Body, expose, cam, slit, radar, ripple, box, wheel, poly, join, shift, truss, TAU
from outsider_g import mast, plan
from outsider_h import noise
from outsider_i import clock_from, frame

SIZE = (300, 218)
PARAMS = {
    "object": {"default": "any", "choices": ["any", "truss", "mast", "plan", "frame", "tray", "cube", "pair"],
               "help": "What is in front of the sheet: a lattice beam, a tapered mast with fittings, a flat plan of rooms, a space frame bigger than the sheet, a tray of small parts, one cube, or a lattice and a plan together."},
    "motion": {"default": "any", "choices": ["any", "rock", "spin", "spin_up"],
               "help": "How it moves while the sheet looks: rocking to and fro, turning steadily, or turning faster and faster."},
    "amount": {"default": 1.0, "min": 0.1, "max": 4.0,
               "help": "How much it moves. Low keeps the thing whole and bent; high tears it into blades and repeats."},
    "clock": {"default": "any", "choices": ["any", "slit", "lumpy", "line", "radar", "ripple"],
              "help": "The order in which the sheet is exposed: a clean sweep, a sweep with hills and hollows, outward from a wandering line, round a centre, or outward from a point."},
    "lump": {"default": 0.5, "min": 0.0, "max": 1.2,
             "help": "Height of the hills in a lumpy clock. 0 is the clean sweep; about 0.5 closes rings and limbs; over 0.9 everything turns to marbling."},
    "grain": {"default": 0.035, "min": 0.012, "max": 0.1,
              "help": "Size of the hills: small numbers give a few large organs, large numbers many small cells."},
    "generations": {"default": 0, "min": 0, "max": 4,
                    "help": "How many times the finished drawing is used as the clock for drawing the same thing again (time = distance from the last drawing's lines)."},
    "reach": {"default": 70.0, "min": 20.0, "max": 160.0,
              "help": "For line clocks and generations: how many mm from a line the exposure travels in the whole time. Short reach repeats the motion many times."},
    "tilt": {"default": 0.4, "min": 0.0, "max": 1.1,
             "help": "How far the view looks down on the object, in radians. 0 is flat on."},
    "pen": {"default": 0.28, "min": 0.15, "max": 0.6, "help": "Pen width in mm."},
}

def _tray(rng):
    bs = []
    for _ in range(int(rng.integers(14, 30))):
        k = rng.integers(4); s = rng.uniform(10, 34)
        part = [box(s, s * rng.uniform(.3, 1.5), s * rng.uniform(.3, 1.5)), wheel(s * .7, int(rng.integers(2, 7)), 32),
                join(box(s * 1.6, 3, 3), shift(wheel(s * .4, 3, 24), (s * .8, 0, 0))), truss(s * 2.5, s * .4, 5)][k]
        bs.append(dict(part=part, at=(rng.uniform(20, 280), rng.uniform(20, 198), 0), own=rng.uniform(.4, 2.5) * rng.choice([-1, 1]), axis=rng.normal(size=3), phase=rng.random()))
    return bs

def _objects(kind, rng):
    """-> list of dicts(part, at, own, axis, phase). own scales the shared motion for that part."""
    c = (150 + rng.uniform(-25, 25), 109 + rng.uniform(-20, 20), 0)
    ax = lambda: (rng.uniform(-.3, .3), rng.uniform(-.3, .3), 1)
    one = lambda part, own=1.: dict(part=part, at=c, own=own, axis=ax(), phase=0.)
    if kind == "truss": return [one(truss(rng.uniform(200, 290), rng.uniform(18, 60), int(rng.integers(10, 24))))]
    if kind == "mast": return [one(mast(rng, rng.uniform(220, 290), int(rng.integers(14, 26)), rng.uniform(26, 50), rng.uniform(6, 20)))]
    if kind == "plan": return [dict(part=plan(rng, rng.uniform(180, 260), rng.uniform(60, 160), int(rng.integers(4, 7))), at=c, own=1., axis=(0, 0, 1), phase=0.)]
    if kind == "frame": return [one(frame(16, 11, rng.uniform(26, 44), rng.uniform(14, 30)), .45)]
    if kind == "cube": return [dict(part=box(*rng.uniform(70, 140, 3)), at=c, own=1.3, axis=rng.normal(size=3), phase=0.)]
    if kind == "tray": return _tray(rng)
    if kind == "pair":
        return [dict(part=plan(rng, 250, rng.uniform(90, 160), 5), at=c, own=.5, axis=(0, 0, 1), phase=0.),
                one(truss(rng.uniform(220, 280), rng.uniform(18, 34), int(rng.integers(14, 24))), rng.choice([-1, 1]))]
    raise ValueError(kind)

def _theta(motion, amount, rng):
    if motion == "rock":
        a, f = rng.uniform(.5, 1.1) * amount, rng.uniform(1.2, 3.2); a2, f2 = rng.uniform(0, .35) * amount, rng.uniform(4, 7); p = rng.random() * TAU
        return lambda t: a * np.sin(TAU * f * t + p) + a2 * np.sin(TAU * f2 * t)
    if motion == "spin":
        k = rng.uniform(.3, .9) * amount * rng.choice([-1, 1]); return lambda t: TAU * k * t
    k = rng.uniform(1.2, 3.) * amount * rng.choice([-1, 1]); return lambda t: TAU * k * t * np.abs(t) ** 2 if True else None

def _wander(rng, n=3000):
    """a wandering line across the sheet, for the line clock"""
    t = np.linspace(0, 1, n); x = 20 + 260 * t; y = 109 + sum(rng.normal() * 45 / k * np.sin(TAU * (k * .7 * t + rng.random())) for k in range(1, 6))
    x = x + sum(rng.normal() * 30 / k * np.sin(TAU * (k * .9 * t + rng.random())) for k in range(1, 5))
    return np.c_[x, np.clip(y, 8, 210)]

def _clock(kind, P, seed, rng):
    """-> (phi, t0, t1)"""
    if kind == "slit" or (kind == "lumpy" and P["lump"] <= 0):
        return (slit(), 0., 1.) if rng.random() < .75 else ((lambda x, y: y / 218.), 0., 1.)
    if kind == "lumpy":
        nz = noise(seed + 1000, int(rng.integers(5, 10)), P["grain"]); amp = P["lump"]; down = rng.random() < .2
        return (lambda x, y: (y / 218. if down else x / 300.) + amp * nz(x, y)), -.2 - amp * .4, 1.2 + amp * .4
    if kind == "line":
        phi, mx = clock_from([_wander(rng)], P["reach"] * 1.6); return phi, 0., mx
    if kind == "radar": return radar(150 + rng.uniform(-60, 60), 109 + rng.uniform(-40, 40), a0=rng.random() * TAU), 0., 1.
    if kind == "ripple": return ripple(rng.uniform(30, 270), rng.uniform(30, 190), rng.uniform(170, 280)), 0., 1.
    raise ValueError(kind)

def generate(seed, **params):
    """-> (strokes, size). strokes: list of (N,2) mm arrays; size (300, 218)."""
    P = {k: v["default"] for k, v in PARAMS.items()}
    for k, v in params.items():
        if k not in PARAMS: raise KeyError(f"unknown parameter {k}")
        spec = PARAMS[k]
        if "choices" in spec:
            if v not in spec["choices"]: raise ValueError(f"{k} must be one of {spec['choices']}")
        else: v = type(spec["default"])(min(max(float(v), spec["min"]), spec["max"]))
        P[k] = v
    rng = np.random.default_rng(seed)
    kind = P["object"] if P["object"] != "any" else rng.choice(["truss", "mast", "plan", "frame", "tray", "cube", "pair"], p=[.22, .22, .12, .1, .12, .06, .16])
    motion = P["motion"] if P["motion"] != "any" else rng.choice(["rock", "spin", "spin_up"], p=[.5, .25, .25])
    clock = P["clock"] if P["clock"] != "any" else rng.choice(["slit", "lumpy", "line", "radar", "ripple"], p=[.14, .5, .22, .07, .07])
    objs = _objects(str(kind), rng); th = _theta(str(motion), P["amount"], rng)
    bodies = [Body(*o["part"], axis=o["axis"], at=o["at"], theta=(lambda o: lambda t: o["own"] * th(t) + TAU * o["phase"])(o)) for o in objs]
    C = cam(rng.uniform(-.3, .3), P["tilt"] if kind != "plan" else 0.)
    phi, t0, t1 = _clock(str(clock), P, seed, rng)
    nt = 6000 if kind in ("frame", "tray") else 5000
    st = expose(bodies, phi, C, nt=nt, t0=t0, t1=t1, wrap=(clock == "radar"))
    for _ in range(int(P["generations"])):
        if not st: break
        phi, mx = clock_from(st, P["reach"]); st = expose(bodies, phi, C, nt=nt, t0=0., t1=mx)
    return [np.asarray(s["p"] if isinstance(s, dict) else s) for s in st], SIZE

def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=0); ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--set", action="append", default=[], metavar="name=value")
    ap.add_argument("--tag", default="gen", help="prefix of the saved names")
    ap.add_argument("--list", action="store_true", help="print the parameters and stop")
    a = ap.parse_args()
    if a.list:
        for k, v in PARAMS.items():
            rng_ = v.get("choices") or f"{v['min']}..{v['max']}"; print(f"{k} = {v['default']}  [{rng_}]\n    {v['help']}")
        return
    par = {}
    for s in a.set:
        k, v = s.split("=", 1); par[k] = v if "choices" in PARAMS[k] else float(v)
    from ink import save, ROOT
    for seed in range(a.seed, a.seed + a.count):
        st, size = generate(seed, **par)
        name = f"{a.tag}-{seed:04d}" + "".join(f"-{k}-{v}" for k, v in par.items()); n = name; i = 1
        while (ROOT / "outsider" / "all" / f"{n}.jpg").exists(): i += 1; n = f"{name}-v{i}"
        print(save("outsider", n, st, size, seed, par, pen=float(par.get("pen", PARAMS["pen"]["default"]))), len(st), "strokes")

if __name__ == "__main__":
    main()
