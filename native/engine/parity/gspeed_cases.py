"""The gspeed cases: every built-in Gesture Studies study that draws in Rust, at its defaults, over
a fixed list of seeds (a study without a seed control draws one drawing at any seed: settings of
its own controls instead, `settings`).

    .venv/bin/python native/engine/parity/gspeed_cases.py OUT_JSON [--seeds N] [--edits]

Writes `[{"label", "study", "seed", "params", "warm"}]`, the params exactly as the bench sends them.
"""
from __future__ import annotations

import json
import sys

import common  # noqa: F401  (before any axibridge import)

#: the sheet seeds (`gesture_sheets.py`'s: 7000 + 101 i)
SEEDS = [7000 + 101 * i for i in range(64)]
#: each study is first drawn once at this seed, untimed and not compared (`"warm": true`): it loads
#: the library hands and tempos, as an open bench has; the timed seeds then each start with the
#: per-process memos (clothoid fits, trails) holding only other seeds' work, as a seed edit does
WARM = 1
#: not drawn in Rust (GESTURE-PORT.md, slice 6 part 2d)
SKIP = {"sampler"}


def studies() -> list[tuple[str, dict]]:
    from axibridge.sources._gesture_studies import studies as ST
    idx = json.loads((common.REPO / "axibridge/sources/_gesture_studies/studies/index.json").read_text())
    return [(sid, ST.builtin(sid).model_dump()) for sid in idx["order"] if sid not in SKIP]


def cases(n_seeds: int = 8) -> list[dict]:
    out = []
    for sid, st in studies():
        keys = {c.get("key") or c["path"] for c in st["controls"]}
        if "seed" in keys:
            for s in [WARM] + SEEDS[:n_seeds]:
                out.append({"label": f"{sid} seed {s}", "study": sid, "seed": s, "warm": s == WARM,
                            "params": {"study": st, "values": {"seed": s}}})
            continue
        # no seed control: these studies draw the same drawing at any recipe seed (measured: the
        # four of them), so their rows are settings of their own controls instead
        out.append({"label": f"{sid} warm", "study": sid, "seed": WARM, "warm": True, "params": {"study": st, "values": {}}})
        for i, v in enumerate(settings(st, n_seeds)):
            out.append({"label": f"{sid} setting {i} {json.dumps(v)}", "study": sid, "seed": None, "warm": False,
                        "params": {"study": st, "values": v}})
    return out


def settings(st: dict, n: int) -> list[dict]:
    """n settings of a study without a seed control: the defaults, then each numeric control at a
    quarter, the middle and three quarters of its range and each choice control's other choices,
    round robin over the controls."""
    from axibridge.sources._gesture_studies import frozen_library as FL
    from axibridge.sources._gesture_studies import studies as ST
    ctrls = {c.key: c for c in ST.check_study(ST.Study(**st), FL.FrozenLibrary()).controls}
    per = []
    for c in st["controls"]:
        k = c.get("key") or c["path"]
        if c["type"] in ("int", "float"):
            vals = [c["min"] + f * (c["max"] - c["min"]) for f in (0.25, 0.5, 0.75)]
            if c["type"] == "int":
                vals = list(dict.fromkeys(int(round(v)) for v in vals))
        elif c["type"] == "choice":
            vals = [x for x in ctrls[k].choices if x != _at(st, c)]
        else:
            continue
        per.append([{k: v} for v in vals])
    out, i = [{}], 0
    while len(out) < n and any(per):
        q = per[i % len(per)]
        if q:
            out.append(q.pop(0))
        i += 1
    return out[:n]


def _at(st: dict, c: dict):
    """A control's value in the study's own recipe (its first path)."""
    path = c.get("path") or (c.get("paths") or [None])[0]
    if path is None:
        return None
    v = st["recipe"]
    for part in path.split("."):
        try:
            v = v[int(part)] if isinstance(v, list) else v[part]
        except (KeyError, IndexError, ValueError, TypeError):
            return None
    return v


def edit_cases(studies_only: set | None = None) -> list[dict]:
    """Dial edits: per study, for each numeric or choice control, the study at seed 7000 (untimed,
    `"warm": true`), then the same with that one control moved (numbers: to the middle of their range,
    or a quarter in when the default is the middle; choices: the next choice). The edited draw's time
    is what moving the dial costs on an open bench."""
    from axibridge.sources._gesture_studies import frozen_library as FL
    from axibridge.sources._gesture_studies import studies as ST
    out = []
    for sid, st in studies():
        if studies_only and sid not in studies_only:
            continue
        keys = {c.get("key") or c["path"] for c in st["controls"]}
        base = {"seed": SEEDS[0]} if "seed" in keys else {}
        ctrls = {c.key: c for c in ST.check_study(ST.Study(**st), FL.FrozenLibrary()).controls}
        out.append({"label": f"{sid} warm", "study": sid, "seed": WARM, "warm": True,
                    "params": {"study": st, "values": {"seed": WARM} if "seed" in keys else {}}})
        for c in st["controls"]:
            k = c.get("key") or c["path"]
            if k == "seed":
                continue
            if c["type"] in ("int", "float"):
                lo, hi, d = c["min"], c["max"], _at(st, c)
                v = (lo + hi) / 2
                if d is not None and abs(v - d) < 1e-9 * max(1, abs(hi - lo)):
                    v = lo + (hi - lo) / 4
                if c["type"] == "int":
                    v = int(round(v))
            elif c["type"] == "choice":
                chs = ctrls[k].choices
                d = _at(st, c)
                v = chs[(chs.index(d) + 1) % len(chs)] if d in chs else chs[0]
            else:
                continue
            out.append({"label": f"{sid} base for {k}", "study": sid, "seed": SEEDS[0], "warm": True,
                        "params": {"study": st, "values": dict(base)}})
            out.append({"label": f"{sid} edit {k} = {v}", "study": sid, "seed": SEEDS[0], "edit": k,
                        "params": {"study": st, "values": {**base, k: v}}})
    return out


if __name__ == "__main__":
    n = int(sys.argv[sys.argv.index("--seeds") + 1]) if "--seeds" in sys.argv else 8
    cs = edit_cases() if "--edits" in sys.argv else cases(n)
    common.P(sys.argv[1]).write_text(json.dumps(cs))
    print(f"{len(cs)} cases, {len({c['study'] for c in cs})} studies")
