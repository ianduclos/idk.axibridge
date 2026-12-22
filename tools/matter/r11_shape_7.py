from r11_shape_lib import *
W = H = 760; q, _ = black(14, (10, 10, 740, 740)); p = chain([smooth(x, 3) for x in q]); L, n, c = one_line(p, 6, 3); print(n, c, len(L)); t = time.time(); tr, into, end = journeys(L[0], 1100, 1.5, .5, 1.); print(tr.shape, round(time.time() - t), "s")
ln = np.hypot(*np.diff(tr, axis=1).transpose(2, 0, 1)).sum(1); print(np.quantile(ln, (.1, .5, .9, 1)))
out = [s for x, m, l in zip(tr, into, ln) if l > .8 for s in P([res(x, .5)], RED if m else BLUE, .35)]
out = trim(out, W, H); look("q07", out, (W, H)); put("q07-journeys", out, (W, H), "A tangle, made one closed line, goes slack until it is a plain shape. The line itself is not drawn, only the way each point of it went: red into the body, blue out of it.")
