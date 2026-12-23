from r17_free_q04b import *
def endings(B, S, rng, a, b, side=None, hole=120, wild=.55):
    n = len(S); u = gaussian_filter1d(rng.normal(size=n), 14); u = (u - u.min()) / np.ptp(u); th = a + (b - a) * np.clip((1 - wild) * u + wild * rng.beta(1.3, 1.6, n), 0, 1)
    fe = LinearTriInterpolator(Triangulation(*B.R.T, B.T), np.log10(strain(B) + 1e-4)); out = []
    for q, t in zip(S, th):
        p = res(q["p"], 1.); v = gaussian_filter1d(np.ma.filled(fe(*p.T), -4), 6) - (side(p) if side else 0); on = np.where(v > t)[0]
        if len(on) < 40: continue
        for r in np.split(on, np.where(np.diff(on) > hole)[0] + 1):
            if len(r) > 40: out.append({**q, "p": p[r[0]:r[-1] + 1]})
    return out
def printed(depth, pitch, w, c): return [dict(p=np.c_[x, y + .35 + d], w=w, c=c) for d in np.arange(0, depth, pitch)]
def fitin(S, turn, flip, box):
    c, s = np.cos(turn), np.sin(turn); M = A([[c, s], [-s, c]]) @ np.diag([-1. if flip else 1., 1.]); q = [z["p"] @ M for z in S]; P = np.vstack(q); lo, hi = P.min(0), P.max(0); k = min(box[2] / (hi[0] - lo[0]), box[3] / (hi[1] - lo[1])); m = A([box[0], box[1]]) + (A(box[2:]) - (hi - lo) * k) / 2
    print("scale", k); return [{**z, "p": (p - lo) * k + m} for z, p in zip(S, q)]
if __name__ == "__main__":
    B = pickle.loads(Path(SC + "q04b.pkl").read_bytes()); rng = np.random.default_rng(5)
    S = B.carry(endings(B, printed(300, .62, .4, "#17150F"), rng, -.8, .15, side=lambda p: np.clip((150 - p[:, 0]) / 160, 0, 1.5) * .5), 4.)
    ims = []
    for j, (t, fl) in enumerate([(0, 0), (150, 0), (0, 1), (65, 1), (-35, 0), (205, 1)]):
        f = look(f"q04c{j}", fitin(S, np.radians(t), fl, (24, 24, 546, 372)), T); im = Image.open(f); im.thumbnail((1000, 1000)); ims.append(im)
    Z = Image.new("RGB", (2010, 2140), "#888"); [Z.paste(im, (i % 2 * 1010, i // 2 * 715)) for i, im in enumerate(ims)]; Z.save(SC + "c.jpg")
