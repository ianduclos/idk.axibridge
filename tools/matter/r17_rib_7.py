"""The same ribs ruled four times with one pale pen. Between passes the paper was pulled and stayed there: four in one above, a veil below."""
from r17_rib_kit import *
rng = np.random.default_rng(6); SZ = (420, 594); W = 5.; pitch = 10.2; C = "#A3BFA9"; y = np.arange(12, 582, .5)
#        x, where it lets go, over how many mm
c = spline([(0, 452, 16), (70, 440, 18), (128, 392, 22), (170, 290, 40), (214, 178, 90), (268, 128, 150), (322, 160, 130), (366, 262, 60), (420, 330, 30)])
hem = lambda *q: (lambda h: (h[:, 0], h[:, 1]))(spline(q))
HEM = [hem((0, 574), (140, 560), (280, 571), (420, 548)), hem((0, 512), (110, 536), (250, 556), (420, 512)), hem((0, 486), (90, 500), (230, 540), (330, 500), (420, 440)), hem((0, 474), (100, 470), (210, 500), (300, 470), (420, 372))]
S = []; X = np.arange(18, 392, pitch)
for i, x in enumerate(X):
    c0, w0 = np.interp(x, c[:, 0], c[:, 1]), np.interp(x, c[:, 0], c[:, 2])
    for k in range(4):
        d = gaussian_filter1d(ease((y - c0) / w0), 7); s = -1 if i == 9 else 1; z = np.c_[x + s * 15.3 * k / 3 * d, y]
        stop = np.interp(x, *HEM[k]) + rng.normal(0, 1.6)
        S.append(line(z[y < stop], W, C))
S = L.crop(S, (10.6, 10.6, 398.8, 572.8))
if sys.argv[1] == 'save': L.save('a06-the-paper-was-pulled', S, 'One pale green pen, the same ribs ruled four times; between the passes the paper was pulled and stayed there, so crisp ribs become a veil.', T, SZ)
else: show(sys.argv[1], S, T, SZ, boxes=[(100, 320, 130, 95), (220, 130, 130, 95)])
