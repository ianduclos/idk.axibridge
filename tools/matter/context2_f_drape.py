"""context2 / drape (Fable): one drawing is printed on a sheet of stiff cloth; another drawing lies under it as something hard.
The sheet is let fall. Only the print is drawn (and, if asked, the folds). The layer on top has to give way to what is under it.
carried piece: context2_f_cloth.py (cloth that has weight, a floor, and something hard under it).
usage: context2_f_drape.py d01-1 d02-5 ...   saved as f-d01-1"""
import os; os.environ.setdefault("NUMBA_NUM_THREADS", "1")
import sys
from context2_f_cloth import *
import context_o_lib as CL
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import distance_transform_edt as edt, gaussian_filter as gfl
import ink
S = (300, 218); U = 100.   # mm per cloth unit
def material(gen, seed, box=(6, 6, 294, 212), stretch=True, **p):
    z = [np.asarray(q, float)[:, :2] for q in CL.mat(gen, seed, **p)[0] if len(q) > 2]; return [CL.res(q, .5) for q in CL.fit(z, box, stretch)]
def relief(strokes, fat=9., high=.3, soft=1.5, step=.5):
    """a drawing as something hard lying on the table: every line a ridge. height in cloth units on a grid of the sheet"""
    g = CL.raster(strokes, S[0], S[1], step); d = edt(~g) * step; h = high * np.sqrt(np.clip(1 - (d / fat) ** 2, 0, 1)); return gfl(h, soft / step)
def hardfield(h, step=.5, n=150, half=2.8):
    x = np.linspace(-half, half, n); mm = lambda v, s: (v * U + s / 2) / step; X, Y = np.meshgrid(x, x, indexing="ij")
    from scipy.ndimage import map_coordinates
    hh = map_coordinates(h, [mm(Y, S[1]), mm(X, S[0])], order=1, mode="constant"); return ((x[None, None, :] - hh[:, :, None]) * .8).astype(np.float32), np.full(3, -half), x[1] - x[0]
def sheet(r, h, grow=1.0, th=.05, bend=.2, it=4500, grip=.9, lift=None):
    w, t = S[0] / U * grow / 2, S[1] / U * grow / 2; c = Cloth([np.array([[-w, -t], [w, -t], [w, t], [-w, t]])], th, r).close().chords(reach=.12); uv = c.uv[np.unique(c.w, return_index=True)[1]]
    c.X = np.c_[uv, np.full(c.nv, h.max() + .08)] + r.normal(size=(c.nv, 3)) * .002
    c.settle(it, bend=bend, seam=0, g=(0, 0, -.004), floor=((0, 0, 1.), 0.), hard=hardfield(h), skin=.03, damp=.98, stiff=.1, grip=grip); return c, uv
def printed(c, uv, strokes, R, fill=.9, folds=0., w=.35, eps=1.2, keep=3., hide=True):
    """the print carried on the settled sheet, seen through camera R; lines behind a fold are left out"""
    X = (c.X - c.X.mean(0)) @ R.T; sp = np.ptp(X[:, :2], axis=0); k = min(S[0] / sp[0], S[1] / sp[1]) * fill; b = Body(c, R, k, (S[0] / 2, S[1] / 2)); H = Hits(b, S, .3); f = LinearNDInterpolator(uv, b.v); o = []
    for p in strokes:
        q = f((p - [S[0] / 2, S[1] / 2]) / U); ok = ~np.isnan(q[:, 0])
        for l, a in runs(q, ok):
            a = a[~np.isnan(a[:, 0])]
            if not l or len(a) < 3: continue
            if not hide: o += st([a], w); continue
            v = med(behind(H, a, eps), 3) > 0
            o += st([z for hid, z in runs(a, v) if not hid and len(z) > 2 and np.linalg.norm(np.diff(z[:, :2], axis=0), axis=1).sum() > keep], w)
    if folds: o += show(b, S, w=(folds, 0, folds), seams=False, hits=H)
    return o
def cam(r, pitch=.6, yaw=None): return rotm(0, pitch) @ rotm(r.uniform(-.3, .3) if yaw is None else yaw)
G = ["fill_silt_gen", "liquid_drift_gen", "vectors_gen", "nottext_gen", "fill_gen", "loose_gen"]; B = ["contraption_gen", "xray_gen", "volume_gen", "vectors_gen", "outsider_gen"]
def two(r, top=None, under=None, box=(60, 45, 240, 173)):
    t = top or str(r.choice(G)); u = under or str(r.choice(B)); return material(t, int(r.integers(1, 900))), material(u, int(r.integers(1, 900)), box, False)
def d01(r):   # bare: stitches printed on a sheet, a machine under it, seen at a slant
    a, b = two(r, "fill_silt_gen", "contraption_gen"); c, uv = sheet(r, relief(b)); return printed(c, uv, a, cam(r))
def d02(r):   # the same from straight above: only the pulling-in shows
    a, b = two(r, "fill_silt_gen", "contraption_gen"); c, uv = sheet(r, relief(b)); return printed(c, uv, a, np.eye(3), fill=.97)
def d03(r):   # with the folds drawn
    a, b = two(r); c, uv = sheet(r, relief(b)); return printed(c, uv, a, cam(r), folds=.4)
def d04(r):   # high and thin ridges: the sheet tents
    a, b = two(r); c, uv = sheet(r, relief(b, fat=4, high=.55, soft=.8), bend=.5); return printed(c, uv, a, cam(r, .8))
def d05(r):   # the sheet is the under drawing's own print: a drawing laid over itself
    a, b = two(r); u = str(r.choice(B)); s = int(r.integers(1, 900)); a = material(u, s, stretch=False); b = material(u, s, (60, 45, 240, 173), False); c, uv = sheet(r, relief(b)); return printed(c, uv, a, cam(r))
SILT = dict(settle=0, dropped=0, second="no")
def d06(r):   # answer to o-03: one material, whole sheet, the body never drawn; from above. Where the sheet climbs, the stitches crowd and go under
    a = material("fill_silt_gen", int(r.integers(1, 900)), **SILT); b = material(str(r.choice(B)), int(r.integers(1, 900)), (70, 50, 230, 168), False); c, uv = sheet(r, relief(b, fat=7, high=.5, soft=1.), bend=.3); return printed(c, uv, a, np.eye(3), fill=.97)
def d07(r):   # the same, low sun: seen at a slant
    a = material("fill_silt_gen", int(r.integers(1, 900)), **SILT); b = material(str(r.choice(B)), int(r.integers(1, 900)), (70, 50, 230, 168), False); c, uv = sheet(r, relief(b, fat=7, high=.5, soft=1.), bend=.3); return printed(c, uv, a, cam(r, .45), fill=.97)
def d08(r):   # the sheet is too big for the table: pushed together from two sides first, then dropped
    a = material("fill_silt_gen", int(r.integers(1, 900)), **SILT); b = material(str(r.choice(B)), int(r.integers(1, 900)), (70, 50, 230, 168), False); c, uv = sheet(r, relief(b, fat=6, high=.35, soft=1.), grow=1.25, bend=.3, th=.055); return printed(c, uv, a, np.eye(3), fill=1.2)
def haul(c, uv, r, by=(.9, 0.), steps=14, it=350, edge=.12, hard=None, grip=.95, bend=.3, part=1.):
    """after it has fallen, the sheet is taken by one edge (or part of it) and pulled across what lies under it"""
    d = np.asarray(by, float); u = d / np.linalg.norm(d); s_ = uv @ u; t = uv @ [-u[1], u[0]]; P = np.where((s_ > s_.max() - edge) & (np.abs(t - r.uniform(t.min(), t.max()) * (part < 1)) < part * np.ptp(t)))[0]
    for i in range(steps):
        c.X[P, :2] += d / steps; c.X[P, 2] = np.maximum(c.X[P, 2], .06)
        c.settle(it, bend=bend, seam=0, g=(0, 0, -.004), floor=((0, 0, 1.), 0.), hard=hard, skin=.03, damp=.98, stiff=.1, grip=grip, pin=list(P))
    return c
def hauled(r, top="fill_silt_gen", by=None, hide=False, part=1., fat=6, high=.4, **k):
    a = material(top, int(r.integers(1, 900)), **(SILT if top == "fill_silt_gen" else {})); b = material(str(r.choice(B)), int(r.integers(1, 900)), (80, 55, 220, 163), False); h = relief(b, fat=fat, high=high, soft=1.)
    c, uv = sheet(r, h, bend=.3, grow=.8, it=2500); ang = r.uniform(0, 6.283); by = by if by is not None else r.uniform(.5, 1.) * np.array([np.cos(ang), np.sin(ang)]); haul(c, uv, r, by, hard=hardfield(h), part=part, **k)
    return printed(c, uv, a, np.eye(3), fill=.9, hide=hide)
def d09(r): return hauled(r)                       # answer to o-10: fallen, then hauled by one edge over the thing; plan view, NOTHING hidden: where it folds the print lies on itself
def d10(r): return hauled(r, hide=True)            # the same with the folds hiding what is under them
def d11(r): return hauled(r, part=.25)             # taken by a quarter of an edge only
def d12(r): return hauled(r, top=str(r.choice(G)))   # other prints
def saved(name):
    import json; return [CL.res(np.array(q["p"], float), .5) for q in json.load(open(ink.ROOT / "context2" / "all" / (name + ".json")))["strokes"] if len(q["p"]) > 2]
def heaped(strokes, reach=3., high=.45, step=.5):
    """a drawing as its own ground: where its ink is dense it is high. nothing drawn weighs nothing"""
    g = gfl(CL.raster(strokes, S[0], S[1], step).astype(float), reach / step); g = g / np.quantile(g, .995); return high * np.clip(g, 0, 1) ** 1.5
def d13(r, name="o-10-seven-falls"):   # o5's sheet printed on cloth, fallen on its own heaps: the print lies on itself as a hill, then is hauled
    a = saved(name); h = heaped(a); c, uv = sheet(r, h, bend=.3, grow=1., it=2500); ang = r.uniform(0, 6.283); haul(c, uv, r, r.uniform(.3, .6) * np.array([np.cos(ang), np.sin(ang)]), hard=hardfield(h), part=.3)
    return printed(c, uv, a, np.eye(3), fill=.92, hide=False)
def d14(r): return d13(r, "o-09-dragged-without-calm")
if __name__ == "__main__":
    import time, traceback
    for nm in sys.argv[1:]:
        t = time.time(); f, sd = nm.split("-"); r = np.random.default_rng(int(sd))
        try: o = crop(globals()[f](r), S); ink.save("context2", "f-" + nm, o, S, int(sd), {"probe": f}); print(nm, len(o), round(time.time() - t, 1), flush=True)
        except Exception: traceback.print_exc()
