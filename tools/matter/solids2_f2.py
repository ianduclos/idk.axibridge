"""solids2 / f, second probes, on o3's passing generator (solids2_o_pass.py): the lump is not shown whole.
Rectangles that are never drawn lie on the sheet; the lump's lines are drawn only inside them, and where a line
leaves a rectangle the pen runs along that rectangle's edge instead (carried rule, untouched: solids2_carry.serve).
usage: solids2_f2.py b01-2 b02-2 ..."""
import os, sys, time; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import solids2_o_pass as P
from solids2_o_pass import *
from solids2_carry import serve
from exceptions_refusal import apportion

def lands(r, lots=6, vacancy=.25, setback=(3, 16)):
    out = apportion(r, lots, S, vacancy, setback); return [tuple(b) for b in (out[0] if isinstance(out, tuple) else out)]
def through(o, boxes, each=True, patience=None, w=None):
    """each=True: every line is served on its own (its first exit is pressed). False: one count per rectangle, so only the first line to leave is pressed."""
    out = []
    for b in boxes:
        if each:
            for s in o:
                for q in serve(b, [np.asarray(s["p"])[:, :2]], patience)[0]: out.append({**s, "p": q, "w": w or s["w"]})
        else:
            ps, _, _ = serve(b, [np.asarray(s["p"])[:, :2] for s in o], patience); out += st(ps, w or .4)
    return out
def scaled(o, k, at=(150, 109)): return [{**s, "p": (np.asarray(s["p"])[:, :2] - [150, 109]) * k + at} for s in o]
def b01(r): sz, o = q14(r); return sz, through(o, lands(r, 6), each=False)            # six windows, one pressed exit each
def b02(r): sz, o = q14(r); return sz, through(o, lands(r, 6), each=True)             # every line that leaves is pressed
def b03(r): sz, o = q12(r); return sz, through(o, lands(r, 3, 0.), each=False, patience=3)   # the wide one, three lands, patience 3
def b04(r): sz, o = q14(r); return sz, through(scaled(o, 2.3), [(14, 12, 286, 206)], each=True)   # far too near; the sheet itself refuses
def b05(r): sz, o = q14(r); return sz, through(scaled(o, 1.5, (70, 150)), lands(r, 9, .5), each=True)   # in a corner, most lots vacant
def b06(r):   # the lands are where the passing happened: one rectangle round each wound (bounding box of the rubbed lines), nothing else
    a = outline(r, "cut|soft"); B = body(r); nb = len(B.fs); s = Solid(B - room(a, U(r, .1, .25), path(r, rrot(r), [0, 0, 0], U(r, .6, 1.5), 1.7), size=.85), 1.7, 180); s.crz = rub(s); q = fit(s, cam(r), S, .85); o = look(q, S)
    v = q.v[q.lab >= nb][:, :2]
    if len(v) < 5: return S, o
    x0, y0 = np.percentile(v, 8, axis=0); x1, y1 = np.percentile(v, 92, axis=0); return S, through(o, [(x0, y0, x1, y1)], each=True)
def b07(r): sz, o = q14(r); return sz, through(o, lands(r, 12, .15, (2, 6)), each=False, patience=4)   # twelve small lands
def b08(r):   # two lumps, one set of lands: odd lots show one, even lots the other
    sz, o1 = q14(r); sz, o2 = q14(r); L = lands(r, 8, 0.); return sz, through(o1, L[::2], each=True) + through(o2, L[1::2], each=True)
if __name__ == "__main__":
    import traceback
    for nm in sys.argv[1:]:
        t = time.time(); fn, sd = nm.split("-")
        try: sz, o = globals()[fn](np.random.default_rng(int(sd))); save("solids2", "f-" + nm, crop(o, sz), sz, int(sd), {"probe": nm}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
