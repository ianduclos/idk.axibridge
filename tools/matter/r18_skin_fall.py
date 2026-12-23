"""Falling. One rigid body, thrown and tumbling, exposed at equal moments. Tone at a point is the share of the exposure in which the body covered it; marks lie along that point's own velocity and get longer with speed."""
from r18_skin_wax import *
from r18_skin_gauze import whole
def fall(body, size, p0, v0, grav, a0, om, times, tau, C, W, seed=1, boxes=(), pairs=None, big_=0):
    M = Mat(size, 9.); x, y = M.x, M.y; b0 = F.translate(body, -body.centroid.x, -body.centroid.y); p0, v0, G = A(p0, float), A(v0, float), A([0, grav]); S = []; mid, low, fine = M.fract(26, 11 + seed, 4), M.fract(120, 1 + seed, 3), M.fract(4.5, 21 + seed, 3)
    pose = lambda t: (p0 + v0 * t + .5 * G * t * t, a0 + om * t); at_ = lambda t: (lambda p, a: F.translate(F.rotate(b0, a, origin=(0, 0), use_radians=True), *p))(*pose(t)); pairs = pairs or [(0, 1 + k % (len(C) - 1)) for k in range(len(times))]; under = np.zeros_like(x)
    for n, t0 in enumerate(times):
        tu = tau[n] if np.ndim(tau) else tau; sub = np.linspace(-.5, .5, 13) * tu; cov = sum(M.inside(at_(t0 + d)) for d in sub) / 13.; (p, a), v = pose(t0), v0 + G * t0; vx, vy = v[0] - om * (y - p[1]), v[1] + om * (x - p[0]); sp = np.hypot(vx, vy); an = np.arctan2(vy, vx); run = float(np.median(sp[cov > .5])) * tu if (cov > .5).any() else 20.
        cr, sr = np.cos(-a), np.sin(-a); X, Y = (x - p[0]) * cr - (y - p[1]) * sr, (x - p[0]) * sr + (y - p[1]) * cr; own = np.sin(X / 17. + 1.3 * np.sin(Y / 23.)) + .6 * np.sin(Y / 11. - X / 31.) if not big_ else np.clip(X / big_ + .35 * np.sin(Y / (big_ * .6)), -1.4, 1.4); tone = cov ** 1.15; free = np.clip(1 - under * .8, .2, 1); l0 = max(5, .35 * run); print(n, "blur mm", round(run, 1))
        i, j = pairs[n]; S += lay(np.clip(tone * (.62 + .10 * low), 0, 1) * free * M.on, an, W[i], C[i], 300000, (l0 * 1.2, l0 * 1.2 + max(30, 1.8 * run)), .05, 60 + 9 * n + seed)
        S += lay(np.clip(tone * (.62 + .30 * own * (.35 + .65 * np.exp(-run / 28.)) + .10 * mid + .08 * fine), 0, 1.) * free * M.on, an + .03, W[j], C[j], 300000, (l0, l0 + max(18, 1.3 * run)), .06, 63 + 9 * n + seed)
        k = 1 + (j % (len(C) - 1)); S += lay(np.clip(tone * sig((own - .55) / .22) * .75, 0, 1) * free * M.on, an - .05, W[k], C[k], 300000, (l0 * .7, l0 * .7 + max(12, run)), .08, 66 + 9 * n + seed); under = np.maximum(under, tone)
    return ease_off(L.crop(S, (9, 9, size[0] - 18, size[1] - 18)), size, 5, .2), size, boxes
C9 = ("#C6D3C0", "#C8553D", "#2F5D8A", "#3B2A4A"); W9 = (1.5, .5, .5, .3)
def d1(): return fall(whole(wax(717, 190, 0, 0, 0)), (420., 594.), (95, 92), (52, 4), 62, .3, .62, (0, .95, 1.75, 2.5, 3.2, 3.85), .17, ("#C9CFDC", "#2E7D74", "#A8386A", "#2C2A4C"), W9, boxes=((80, 80), (190, 230), (280, 440)))
def d2(): return fall(whole(wax(1079, 200, 0, 0, 0)), L.A2, (60, 300), (128, -178), 72, 2.0, -.85, (0, .8, 1.6, 2.4, 3.15, 3.8), .13, ("#E2D3A4", "#5276B8", "#B5475C", "#2B2E3E"), W9, boxes=((60, 280), (300, 80), (480, 200)))
def d3(): return fall(whole(wax(1079, 330, 0, 0, 0)), (420., 594.), (95, 120), (70, 10), 88, .2, .50, (0, 1.15, 2.2, 3.15), (.05, .28, .5, .75), ("#C9CFDC", "#2E7D74", "#A8386A", "#2C2A4C"), W9, boxes=((80, 80), (190, 230), (280, 440)), big_=75., seed=3)
def d4(): return fall(whole(wax(552, 420, 0, 0, 0)), L.A2, (110, 90), (118, -20), 60, .5, .62, (0, 1.05, 2.0, 2.9), (.04, .26, .5, .8), ("#E2D3A4", "#5276B8", "#B5475C", "#2B2E3E"), W9, boxes=((60, 80), (300, 130), (440, 250)), big_=95., seed=2)
def go(n): S, size, b = globals()[n](); L8.check(S, size); print(show(n, S, T8, size, [(x, y, 60, 45) for x, y in b]))
if __name__ == "__main__": [go(n) for n in sys.argv[1:]]
