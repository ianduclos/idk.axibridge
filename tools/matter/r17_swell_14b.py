from r17_swell_14 import *
def packed(size, w, ang, top, k, x0=11, x1=409):
    "shut for `top` mm, then every step a little longer than the last"
    y, st, S = -60., w * .95, []
    while y < size[1] + 60: S.append(dict(p=A([[x0, y + (x0 - 210) * np.tan(ang)], [x1, y + (x1 - 210) * np.tan(ang)]]), w=w, c=INK)); y += st; st = w * .95 if y < top else st * k
    return S
p = silk(fit([hand("dance_levitation", 4, 1.3, (0, 0, 100, 100))[0] * A([-1, 1])], (-30, 20, 480, 560), .35)[0], 3); s = np.linspace(0, 1, len(p)); yy = np.clip(p[:, 1] / 594, 0, 1)
print(p[0], p[-1]); r = .45 + 62 * ease((yy - .12) / .8) ** 1.3 * (.45 + .55 * swell(p, 0, 1, "breath", 40, 0, 5)); r = gaussian_filter1d(r, 40)
S = L.crop(outside(packed(UP, 1.5, .1, 190, 1.028), body(p, r)), (11, 11, 398, 572)); S = [{**q, "p": q["p"][:, ::-1] * [1, -1] + [0, 420]} for q in S]; show("q14d", S, T, L.A2, [(120, 100, 90, 90), (380, 200, 90, 90)])
if len(sys.argv) > 1: L.save(sys.argv[1], S, "A line comes down out of the black. Where it is a hair the rows are packed and hold it exactly; where it swells the rows have run out and only a few are left to say where it is.", T)
