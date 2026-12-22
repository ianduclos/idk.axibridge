"""The command line both generators of the theme share."""
import argparse


def resolve(PARAMS, given):
    bad = set(given) - set(PARAMS)
    if bad:
        raise ValueError(f"unknown parameters: {sorted(bad)}")
    out = {}
    for k, v in given.items():
        d = PARAMS[k]
        if v is None or v == "assessed":
            continue
        if "choices" in d:
            v = next((c for c in d["choices"] if str(c) == str(v)), None)
            if v is None:
                raise ValueError(f"{k} is one of {d['choices']}")
        else:
            v = type(d["min"])(float(v))
            if not d["min"] <= v <= d["max"]:
                raise ValueError(f"{k} is between {d['min']} and {d['max']}")
        out[k] = v
    return out


def cli(generate, PARAMS, prefix, doc):
    import ink
    a = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--count", type=int, default=1)
    a.add_argument("--set", action="append", default=[], metavar="name=value")
    a.add_argument("--name", default=prefix)
    a.epilog = "\n".join(f"  {k}: {v['help']} ({v.get('choices') or [v['min'], v['max']]})" for k, v in PARAMS.items())
    o = a.parse_args()
    p = dict(x.split("=", 1) for x in o.set)
    for s in range(o.seed, o.seed + o.count):
        strokes, size = generate(s, **p)
        print(ink.save("exceptions", f"{o.name}-{s:03d}", strokes, size=size, seed=s, params=p))
