from r17_swell_13 import *
p = silk(fit([hand("dancer_marija", 12, 1.3, (0, 0, 100, 100))[0]], (-20, -10, 460, 610), 1.5)[0], 4); p = A(UP) - p; s = np.linspace(0, 1, len(p))
hair = swell(p, .22, 2.1, "breath", 34, 50, 4) + 5.5 * np.exp(-((s - .335) / .012) ** 2)
def lobes(p, bl, hair, soft, n=16):
    q = along(p); a, b = hair.copy(), hair.copy()
    for at, up, dn, l, r in bl: k = np.where(q < at * q[-1], np.exp(-((q - at * q[-1]) / up) ** 2), np.exp(-((q - at * q[-1]) / dn) ** 2)); a += l * k; b += r * k
    f = np.argsort(np.argsort(bits(n))) / (n - 1); return [unary_union([two(p, a, hair + (b - hair) * (1 - soft * t), 3), body(p, hair, 1.5)]) for t in f]
import r17_swell_13 as M; M.lobes = lobes
S = go("q13b", p, [("#D0A215", [(.22, 60, 130, 66, 6), (.8, 60, 30, 4, 50)]), ("#AF3029", [(.42, 90, 60, 8, 62)]), ("#205EA6", [(.63, 60, 150, 92, 16)])], UP, .74, .5, .2, hair, .75, [(100, 200, 90, 90), (180, 380, 90, 90)])
if len(sys.argv) > 1: L.save(sys.argv[1], S, "Three pens on the same rows make the black. All three leave the same thin line free, but each swells away from it at its own moment, so every swelling is the colour of the two that stayed.", T, UP)
