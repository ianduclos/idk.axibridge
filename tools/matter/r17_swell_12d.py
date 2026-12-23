from r17_swell_12 import *
def bloom(s, at, up, down, big): return big * np.where(s < at, np.exp(-((s - at) / up) ** 2), np.exp(-((s - at) / down) ** 2))
size = UP; p = silk(fit([hand("dance_levitation", 4, 1.3, (0, 0, 100, 100))[0]], (26, -30, 400, 600), 0)[0], 3); s = np.linspace(0, 1, len(p))
r = 1.3 + bloom(s, .30, .035, .16, 78) + bloom(s, .82, .10, .02, 30); r *= 1 - .75 * ease((.02 - np.minimum(s, 1 - s)) / .02)
d = 1.1 * (np.maximum(r, 1.3) / 1.3) ** -.62
if __name__ == "__main__":
    S = notice(p, r, d, rows((11, 11, 398, 572), .72, .5, "#205EA6", .25), 32); show("q12d", S, T, size, [(100, 100, 90, 90), (200, 400, 90, 90)])
    if len(sys.argv) > 1: L.save(sys.argv[1], S, "The line has only so much paper. As a hair it is bright; where it swells the same paper is shared by more rows and the largest part is almost not there.", T, UP)
