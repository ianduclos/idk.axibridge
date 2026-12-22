"""EXCEPTIONS, the Ordinance of Refusals. Rectangles that are never drawn; one ruled zigzag, far too large for any of
them, laid whole on each. A rectangle shows its edge only where the zigzag went out of it.
A parameter left at "assessed" is fixed by the seed.

    .local/gesture/.venv/bin/python tools/matter/exceptions_refusal_gen.py --seed 1 --count 12 --set lots=6
"""
from exceptions_cli import cli, resolve
from exceptions_refusal import H, W, register, sheet

A = "assessed"
PARAMS = dict(
    lots=dict(default=A, min=1, max=24, help="Into how many pieces the sheet is cut; the cuts are never drawn."),
    vacancy=dict(default=A, min=0.0, max=1.0, help="Share of the pieces left empty; at 1 only one rectangle remains."),
    legs=dict(default=A, min=3, max=12, help="How many straight legs the zigzag has."),
    reach=dict(default=A, min=1.2, max=6.0, help="How many times too large the zigzag is for the largest rectangle."),
    joint=dict(default=A, min=0, max=12, help="Which corner of the zigzag stands at the same place in every rectangle; 0 is its end."),
    hearings=dict(default=A, min=1, max=60, help="How many times the zigzag is laid on, each a little beside the last; past 12 it makes a tone."),
    adjournment=dict(default=A, min=1.5, max=7.0, help="How far beside, in mm."),
    patience=dict(default=A, choices=["never", 2, 3, 4, 5, 6], help="At which refusal one rectangle, and only one, gets its whole border."))


def generate(seed, **params):
    v, k = resolve(PARAMS, params), register(seed)
    if k["hearings"] > 4 and ("lots" in v or "vacancy" in v) and "hearings" not in v:
        k["hearings"] = 1 + seed % 4                       # Q3: only the solitary is heard without limit
        k["vacancy"] = min(k["vacancy"], 0.25)
    if v.get("patience") == "never":
        v["patience"] = None
    k.update(v)
    return sheet(seed, **k), (W, H)


if __name__ == "__main__":
    cli(generate, PARAMS, "o-refusal", __doc__)
