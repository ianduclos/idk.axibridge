"""exceptions2, builder, first session: what the Act asked to be brought to the bench."""
import json
import sys
import time

sys.path.insert(0, "tools/matter")
import ink
from exceptions2_release import act, W, H

T = "exceptions2"


def bring(name, seed, **v):
    t = time.time()
    s = act(seed, **v)
    st = [{"p": p, "w": 0.4} for p in s.strokes if len(p) > 1]
    info = dict(v, folds_used=len(s.creases), persons=len([r for r in s.record if r.get("entered")]), paces=s.paces,
                in_order=s.in_order, clinamen_person=s.clin_done, afraid_share=round(s.afraid / max(1, s.steps), 2), record=s.record)
    try:
        ink.save(T, name, st, size=(W, H), seed=seed, params=info)
    except FileExistsError:
        print("exists", name)
        return s
    rel = sum(1 for r in s.record if "released_at" in r)
    det = sum(1 for r in s.record if r.get("detained"))
    lv = [r for r in s.record if r.get("entered")]
    print("   detained", det, "afraid", info["afraid_share"], "paid/due", [(r["paid"], r["due"], r.get("appeals_made", 0)) for r in lv][:8])
    off = [r["offence"] for r in s.record if r.get("offence")]
    print(f"{name}: persons {info['persons']}, released {rel}, paces {s.paces}, order {s.in_order}, offences {off}, {time.time() - t:.1f}s")
    return s


if __name__ == "__main__":
    which = sys.argv[1:] or ["one", "two", "all", "fold", "thin", "out"]
    if "one" in which:
        for sd in (1, 2, 3, 4, 5, 6):
            bring(f"f-a-one-{sd}", sd, persons=1)
    if "two" in which:
        for sd in (1, 2, 3, 4):
            bring(f"f-a-two-{sd}", sd, persons=2)
    if "all" in which:
        for sd in (1, 2, 3, 4, 5, 6):
            bring(f"f-a-order-{sd}", sd)
    if "fold" in which:
        for sd in (2, 5):
            bring(f"f-a-same-{sd}-nofold", sd, persons=1, folds=0)
            bring(f"f-a-same-{sd}-twofolds", sd, persons=1, folds=2)
    if "thin" in which:
        for sd in (11, 12, 13):
            bring(f"f-a-needle-{sd}", sd, persons=1, body="needle", first_only=True)
    if "out" in which:
        for sd in (21, 22, 23):
            bring(f"f-a-penout-{sd}", sd, persons=1, pen="outside", first_only=True)
