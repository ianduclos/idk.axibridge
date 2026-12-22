import sys; sys.path.insert(0, "tools/matter")
from tool_sheets2 import *
def inherit_slow(g=.3, seed=8, n=19, bold=None, sp=15.):
    # as before, but each row takes on only a little of the last row's effort
    r = rg(seed); row = res(rows(r, 20, 198, [0], 9, short=0), .4); s = []; w = row
    f = lambda h: arm(h, (128, 200), 128, 104, d1=-3, d2=2.5, play1=.012, play2=.03)
    for j in range(n):
        o = [0, 26 + sp * j]; I = w + o; a = I + g * (I - f(I))
        s.append(dict(p=a, w=.3)); w = a - o
    return tidy(fit(s, 218, 300, 12)), (218, 300), dict(seed=seed, g=g)
def inherit_b():
    s, z, p = inherit_slow(.55, 14, 13, sp=22.); return s, z, p
def page_fan2():
    # the ruled fan insists longer than the page does; the page's edge is asked for only twice
    r = rg(19)
    D = [(rows(r, 165, 290, np.arange(26, 205, 15.), 7), 3, .28), (spokes((16, 196), [(16 + 262 * np.sin(a), 196 - 188 * np.cos(a)) for a in np.linspace(0, 1.42, 15)]), 6, .3), (box(156, 14, 140, 192, start=1), 2, 1.3)]
    s, z = make(D, (196, 128), 98, 76, -4, 3, .02, .06, 300, 218); return tidy(s), z, dict(seed=19)
def page_alone():
    # the first page again on a wide sheet, other marks, the shoulder low and left
    r = rg(27)
    D = [(rows(r, 14, 290, np.arange(20, 210, 13.), 6.5, short=.25), 5, .3)]
    s, z = make(D, (112, 128), 84, 74, -2.5, 2, .018, .045, 300, 218); return tidy(s), z, dict(seed=27)
if __name__ == "__main__":
    for i in range(7, 13):
        g = lambda i=i: sheet_of(i); g.__name__ = f"seed{i:02d}"; G(g, "r1-")
    for f in (inherit_slow, inherit_b, page_fan2, page_alone): G(f, "s3-")
