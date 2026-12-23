"""b, Q7: a prediction and its correction. The line is told only as a chain of k known bends, each joined to the end of the last, so every error is carried on.
When the end is more than `tol` mm from where it should be, a second pen draws the correction: the straight way back to the true place and heading."""
from r15_debt_bits import *
def b7(f="r14-built/all/a02-one-line", ln=30., k=8, tol=10., n=61, w2=.7, c2="#D14D41", seed=1, w=.3):
    S, size = load(f); out = []; fix = []
    for s in S:
        p = s["p"]; r = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]; m = int(r[-1] // ln); t = np.linspace(0, m * ln, m * (n - 1) + 1); q = np.interp(t, r, p[:, 0]) + 1j * np.interp(t, r, p[:, 1])
        h = np.unwrap(np.angle(np.diff(q))); h = np.r_[h, h[-1]]; B = np.stack([h[a * (n - 1):a * (n - 1) + n] - h[a * (n - 1)] for a in range(m)])
        g = np.random.default_rng(seed); C = B[g.permutation(m)[:k]].copy()
        for _ in range(25):
            i = ((B[:, None] - C[None]) ** 2).mean(2).argmin(1)
            for a in range(k):
                if (i == a).any(): C[a] = np.median(B[i == a], 0)
        i = ((B[:, None] - C[None]) ** 2).mean(2).argmin(1); C = np.stack([blurred(c) for c in C]); print("used", np.bincount(i, minlength=k), "turns", np.degrees(C[:, -1]).round())
        z, th, run = q[0], h[0], [q[0]]; dl = ln / (n - 1)
        for a in range(m):
            st = z + np.cumsum(np.exp(1j * (th + (C[i[a]][:-1] + C[i[a]][1:]) / 2)) * dl); run += list(st); z = st[-1]; th = th + C[i[a]][-1]; true = q[(a + 1) * (n - 1)]
            if abs(z - true) > tol: fix.append(A([[z.real, z.imag], [true.real, true.imag]])); out.append(A(run)); z, th, run = true, h[(a + 1) * (n - 1)], [true]
        out.append(A(run))
    print(len(fix), "corrections")
    R = [dict(p=shapely.get_coordinates(shapely.simplify(shapely.linestrings(np.stack([o.real, o.imag], 1)), .01)), w=w, c="#100F0F") for o in out if len(o) > 2] + [dict(p=x, w=w2, c=c2) for x in fix]
    return L.crop(R, (14, 14, size[0] - 28, size[1] - 28)), size
def blurred(c): from scipy.ndimage import gaussian_filter1d as gf; d = c - np.linspace(c[0], c[-1], len(c)); return gf(d, 2, mode="constant") + np.linspace(c[0], c[-1], len(c))
if __name__ == "__main__":
    k, tol, ln = int(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3]); R, z = b7(k=k, tol=tol, ln=ln); show(f"b7-{k}-{tol:g}-{ln:g}", R, z, [(140, 190, 120, 85), (330, 220, 120, 85)])
