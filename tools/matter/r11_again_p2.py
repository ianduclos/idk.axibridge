"""The pages made by the cycle. python r11_again_p2.py q07 [save]"""
from r11_again_cycle import *
R6, O6, Y6, G6, C6, B6, P6, M6 = "#AF3029", "#BC5215", "#AD8301", "#66800B", "#24837B", "#205EA6", "#5E409D", "#A02F6F"
def note(S, n): print(n, {k: round(sum(len(s["p"]) for s in S if s["k"] == k) / 1000) for k in "gnr"}, "m", flush=True)
def done(name, S, size, why):
    S = trim(S, *size, 0)
    if "save" in sys.argv: keepit(name, S, size, why)
    else: look(name, S, size, 1700); print(ink_time(S))
def big(name, seed, W, H, over=1.25, turn=0., length=1.6): return fit(hand(name, seed, length, (0, 0, 1000, 1000)), (W / 2 - W * over / 2, H / 2 - H * over / 2, W * over, H * over), turn)
def q07(name="q07-worn-through"):
    W, H = 900, 640; w = weather(3, W, H, 60); g = bend(lines(W + 60, H + 60, 2.7, .3, m=-30, d=1.), lambda q: (34 * w.at(q))[:, None] * side(.3)); S = K(g, B6, .4); look("q07-nothing", trim(S, W, H, 0), (W, H))
    a, _ = copyist(S, W, H, 110, 1, INK, .4, 1, at=(W * .55, H * .45), tremble=.42, slip=.7); S += a; note(S, "rut")
    S = worn(S, W, H, 5, .17, 24, 40, uneven=.8); S = regrow(S, W, H, 6, R6, .8, 2, turn_=.014); note(S, "grown")
    n = sorted([s for s in S if s["k"] == "n"], key=lambda s: -len(s["p"])); a, _ = copyist(S, W, H, 45, 2, INK, .4, 3, at=n[0]["p"][20], tremble=.42, slip=.7); S += a; note(S, "copied")
    done(name, S, (W, H), "A copyist carried off along the grain of the ground until his rut wore it through. The torn threads grow back into the hole; a second copyist digs elsewhere and has not worn it through yet.")
def q08(name="q08-pelt-torn"):
    "The ground is a pelt grown from one gesture, always to one side; the rut follows the pelt."
    from r11_again_lean import lean
    W, H = 640, 860; z = [res(p, 1.) for p in big("matisse", 6, W, H, 1.25, .3, 1.)]; S = K(z, G6, .5); G_ = None
    x, G_ = lean(z, W, H, 150, 4, 1., gap=2.7, see=8., m=-25, chunk=(8, 18), tremble=.02, fresh=False); S += K(x, G6, .5); note(S, "pelt"); look("q08-nothing", trim(S, W, H, 0), (W, H))
    a, _ = copyist(S, W, H, 120, 3, INK, .4, 1, at=(W * .5, H * .5), tremble=.42, slip=.7); S += a; S = worn(S, W, H, 5, .17, 22, 30, uneven=.8); S = regrow(S, W, H, 6, M6, .8, 2, turn_=.016, kinds="g"); note(S, "grown")
    done(name, S, (W, H), "The ground is a pelt that grew from one gesture. The rut wears it through and the pelt's own ends grow back.")
def only(S, kinds): return [s for s in S if s["k"] in kinds]
def q09(name="q09-sees-only-what-grew"):
    "One very large wound. The second copyist sees only the long lines of the new growth, not the ground and not the first rut."
    W, H = 960, 680; w = weather(8, W, H, 70); g = bend(lines(W + 80, H + 80, 2.5, 1.2, m=-40, d=1.), lambda q: (46 * w.at(q))[:, None] * side(1.2)); S = K(g, C6, .5); look("q09-nothing", trim(S, W, H, 0), (W, H))
    a, _ = copyist(S, W, H, 130, 5, INK, .4, 1, at=(W * .45, H * .5), tremble=.42, slip=.7, stay=60); S += a
    S = worn(S, W, H, 5, .05, 56, 34, uneven=1.1); S = regrow(S, W, H, 6, R6, .8, 2, turn_=.007, wob=.012); note(S, "grown")
    a, _ = copyist(long(S, "n", 170), W, H, 60, 12, R6, .8, 3, tremble=.6, slip=1.); S += a
    S = regrow(worn(S, W, H, 9, .5, 9, 14, since=3, kinds="gn"), W, H, 3, INK, .4, 4, turn_=.012, wob=.01, kinds="gn"); note(S, "again")
    done(name, S, (W, H), "One wound, worn by a rut. A second copyist sees only the long lines that grew in it, and wears those out in turn.")
def x10(name="x10-worn-marks"):
    "The ground is rows of a mark; the torn ends are ends of marks."
    W, H = 860, 620; w = weather(5, W, H, 60); g = rows("crook", W + 80, H + 80, 17, 11, rowh=11.5, x0=-30, x1=W + 60, y0=-30, y1=H + 60, d=1.); g = bend(g, lambda q: np.c_[20 * w.at(q), 40 * w.at(q)]); S = K(g, P6, .5); look("x10-nothing", trim(S, W, H, 0), (W, H))
    a, _ = copyist(S, W, H, 170, 5, INK, .4, 1, at=(W * .4, H * .5), tremble=.3, slip=.5, chunk=(16, 40), see=7); S += a
    S = worn(S, W, H, 5, .2, 24, 16, uneven=.9); S = regrow(S, W, H, 6, O6, .8, 2, turn_=.012, wob=.015); note(S, "grown")
    done(name, S, (W, H), "A ground of marks, worn through by someone copying it, and grown back by its loose ends.")
def q10(name="q10-all-from-one-line"):
    "No ground. One line, copied until it is a rut; the rut wears itself through; its own broken threads grow out over the empty paper; those are copied."
    W, H = 700, 900; z = [res(p, 1.) for p in big("matisse", 21, W, H, 1.35, .9, .8)]; S = K(z, INK, .4, "r"); look("q10-nothing", trim(S, W, H, 0), (W, H))
    a, _ = copyist(S, W, H, 170, 4, INK, .4, 1, at=z[0][len(z[0]) // 2], tremble=.55, slip=1., stay=60); S += a
    S = worn(S, W, H, 7, -.45, 6, 25, kinds="r", uneven=.5); S = regrow(S, W, H, 6, B6, .8, 2, turn_=.012, wob=.014, kinds="r", some=.12, blind=45, need=60); note(S, "grown")
    a, _ = copyist(long(S, "n", 120), W, H, 70, 9, B6, .8, 3, tremble=.6, slip=1.); S += a
    S = regrow(worn(S, W, H, 9, -.6, 6, 14, since=3, kinds="r"), W, H, 3, R6, .8, 4, turn_=.012, wob=.01, kinds="r", some=.05, blind=45, need=60); note(S, "again")
    done(name, S, (W, H), "Everything here descends from one line: copied into a rut, worn through by its own weight, grown out from its broken threads, and copied again.")
def q11(name="q11-drawn-tight"):
    "A woven ground. The rut is a tight thread, so the cloth gathers to it, then tears along it."
    W, H = 900, 680; w = weather(8, W, H, 70); w2 = weather(13, W, H, 60); a1 = bend(lines(W + 160, H + 160, 4.4, .5, m=-80, d=1.), lambda q: (30 * w.at(q))[:, None] * side(.5)); a2 = bend(lines(W + 160, H + 160, 4.4, -1.1, m=-80, d=1.), lambda q: (30 * w2.at(q))[:, None] * side(-1.1)); S = K(a1, M6, .5) + K(a2, O6, .5); look("q11-nothing", trim(S, W, H, 0), (W, H))
    for k in range(3): a, _ = copyist(S, W, H, 45, 5, INK, .4, k + 1, at=(W * .45, H * .5) if k == 0 else a[-1]["p"][-1], tremble=.42, slip=.5, stay=60); S += a; S = tighten(S, W, H, 48, 46, since=k + 1, most=34)
    S = worn(S, W, H, 5, .35, 13, 20, uneven=.9); S = regrow(S, W, H, 6, B6, .8, 4, turn_=.012, wob=.012); note(S, "grown")
    done(name, S, (W, H), "A woven ground, gathered three times by a rut that is drawn tight like a thread, until the cloth tears along it and its ends grow back.")
def q12(name="q12-ten-times", n=10):
    "The whole cycle ten times over. Old ruts wear away as well. Only the newest rut is safe."
    W, H = 900, 650; w = weather(21, W, H, 70); g = bend(lines(W + 200, H + 200, 2.8, .15, m=-110, d=1.), lambda q: (60 * w.at(q))[:, None] * side(.15)); S = K(g, G6, .5); on = lambda S: sum(int(((s["p"] > 0) & (s["p"] < [W, H])).all(1).sum()) for s in S if s["k"] == "g"); g0 = on(S); look("q12-nothing", trim(S, W, H, 0), (W, H)); r = np.random.default_rng(2); C = [B6, O6, B6, O6, R6]; at = (W * .5, H * .5)
    for k in range(n):
        a, _ = copyist(S, W, H, 38, 40 + k, INK, .4, k + 1, at=at, tremble=.45, slip=.8, stay=80); S += a
        S = worn(S, W, H, 5 + k, .09, 30, 26, uneven=1., since=k + 1); old_ = [s for s in S if s["k"] == "r" and s["t"] <= k]; rest = [s for s in S if not (s["k"] == "r" and s["t"] <= k)]
        if old_: S = rest + [s for s in worn(old_ + a, W, H, 50 + k, .35, 16, 10, uneven=1., since=k + 1, kinds="r") if s["t"] <= k]
        S = regrow(S, W, H, 60 + k, C[k * 5 // n], .8, k + 1, turn_=.009, wob=.012, kinds="gn"); new = sorted([s for s in S if s["k"] == "n" and s["t"] == k + 1], key=lambda s: -len(s["p"])); at = new[int(r.integers(0, 3))]["p"] if len(new) > 3 else [None]; at = at[min(30, len(at) - 1)] if len(new) > 3 else None
        print(k, "ground left", round(on(S) / g0, 3), end=" "); note(S, "")
    done(name, S, (W, H), "Dig, wear through, grow back, ten times on one sheet, each time beginning on what grew last. What is left of the first ground is what nobody happened to walk on.")
def q13(name="q13-torn-by-its-turns"):
    "A line pulled through a sheet of turning lines. Where it turns tightly the sheet gives way, where it runs straight it slips through."
    W, H = 940, 660; c = A([W * .16, H * 1.25]); w = weather(17, W, H, 70); g = bend(spiral(c, 2.7, W, H, m=-60, d=1.), lambda q: np.c_[24 * w.at(q), 30 * w.at(q)]); S = K(g, B6, .5); look("q13-nothing", trim(S, W, H, 0), (W, H))
    z = res(big("river_oxbow", 14, W, H, 1.15, .25, 1.)[0], 1.); t = np.gradient(np.c_[nd.gaussian_filter1d(z[:, 0], 9), nd.gaussian_filter1d(z[:, 1], 9)], axis=0); a = np.unwrap(np.arctan2(t[:, 1], t[:, 0])); bend_ = nd.gaussian_filter1d(np.abs(np.gradient(a)), 30); wide = 3 + 95 * np.clip(bend_ / np.quantile(bend_, .97), 0, 1) ** 1.2; k = cKDTree(z); g2 = weather(23, W, H, 25)
    f = lambda q: (lambda d, i: d < wide[i] * (1 + .5 * g2.at(q)))(*k.query(q)); r = np.random.default_rng(3); out = []
    for s in S:
        m = f(s["p"]); e = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0]))
        for x, y in zip(e[::2], e[1::2]): m[max(0, x - int(r.exponential(26))):y + int(r.exponential(26))] = True
        e = np.flatnonzero(np.diff(np.r_[0, (~m).astype(int), 0])); out += [{**s, "p": s["p"][x:y]} for x, y in zip(e[::2], e[1::2]) if y - x > 8]
    S = out + K([z], INK, .5, "r"); S = regrow(S, W, H, 6, O6, .8, 2, turn_=.009, wob=.008); note(S, "grown")
    a, _ = copyist(long(S, "n", 60) + long(S, "r", 60), W, H, 110, 31, INK, .5, 3, at=z[int(np.argmax(bend_))], tremble=.5, slip=1.); S += a
    done(name, S, (W, H), "A line pulled through a sheet. Where it turns tightly the sheet gives way and the ends grow back large; a copyist who sees only the line and the growth makes part of it heavy.")
def t12(): "Not a page: the same run, 25 rounds, to see whether the loss of ground levels off."; q12("q12-25-rounds", 25)
if __name__ == "__main__":
    for n in sys.argv[1:]:
        if n != "save" and n in globals(): t0 = time.time(); globals()[n](); print(n, round(time.time() - t0, 1), "s")
